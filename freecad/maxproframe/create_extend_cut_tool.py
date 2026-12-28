import os
from collections import namedtuple
from functools import partial
from types import SimpleNamespace

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui

from freecad.maxproframe._utils import (
    check_choice,
    check_subelement,
    is_extrudedcutout,
    is_foldedbar,
    is_profile,
    is_trimmedbody,
    resolve_object,
)
from freecad.maxproframe.create_end_miter_tool import (
    GAP_DELAY_MS,
    _alive,
    _alive_document,
    _base_profile,
    _ctrl_held,
    _failures,
    remove_overlay,
    scene_graph,
)
from freecad.maxproframe.create_profiles_tool import place_in_container_of
from freecad.maxproframe.error_messages import bring_into_sight
from freecad.maxproframe.expression_fields import bind, expression_of, expressions_of, restore_expressions
from freecad.maxproframe.ff_tools import (
    ICONPATH,
    QT_TRANSLATE_NOOP,
    UIPATH,
    add_command,
    get_param_group,
    translate,
)
from freecad.maxproframe.folded_bar import bar_chain, release_piece, segment_at
from freecad.maxproframe.folded_bar_ends import free_end_tubes, is_whole_bar, whole_bar_target_message
from freecad.maxproframe.folded_chain import base_profile
from freecad.maxproframe.miter_geometry import TOLERANCE
from freecad.maxproframe.profile_chain import bent_problem, is_bent, is_chain, miter_problem, refuse_bent
from freecad.maxproframe.qt_lifetime import invalidate_wrapper_on_destroy, keep_alive_until_destroyed
from freecad.maxproframe.recompute_gate import RecomputeGate
from freecad.maxproframe.trimmed_profile import (
    AUTO,
    CUT_PATH,
    END,
    START,
    TARGET_PLACE,
    WHOLE_ENDS,
    TrimmedProfile,
    ViewProviderTrimmedProfile,
    _profile_of,
    asks_side,
    confirm_side,
    ends_whole_once_changed,
    face_normal,
    in_frame_of,
    is_flat_face,
    leave_ends_whole,
    pick_target,
    saved_end,
    whole_bent_problem,
)
from freecad.maxproframe.ui_forms import load_form

# Highlight kinds while the panel is open: the target, the profiles to cut (or their previews),
# and the pieces the previews cut off.
TARGET = "target"
PROFILE = "profile"
DISCARDED = "discarded"
HIGHLIGHT_COLORS = {TARGET: (1.0, 0.5, 0.0), PROFILE: (0.0, 0.4, 1.0), DISCARDED: (1.0, 0.1, 0.1)}
# Volume, in mm3, below which a cut-off piece is nothing to show.
DISCARDED_MIN_VOLUME = 1e-6
# Highlight lines: width in pixels, and how far, in mm, a curved edge may stray from its line.
HIGHLIGHT_WIDTH = 3
HIGHLIGHT_DEFLECTION = 0.5

# The joints a trim makes: the TrimmedProfileType values of trimmed_profile.TrimmedProfile.
JOINTS = ("Notch", "End Miter", "Extend Cut")

# The trim previewing a profile, and (body, visibility) of the bodies it hides, as they were before.
_Preview = namedtuple("_Preview", ("obj", "profile", "visibility"))


def _trim_chain(obj):
    """``obj`` and the bodies it is built on, through trims and cutouts."""
    while obj is not None:
        yield obj
        if is_trimmedbody(obj):
            obj = obj.TrimmedBody
        elif is_extrudedcutout(obj):
            obj = obj.baseObject[0] if obj.baseObject else None
        else:
            obj = None


def _in_document(obj):
    """Whether ``obj`` is still in its document: a deleted object kept for Undo still has a Document."""
    if not _alive(obj):
        return False
    try:
        return obj.Document.getObject(obj.Name) == obj
    except Exception:
        return False


def _cut_off_piece(trim):
    """The piece the trim ``trim`` cuts off its body."""
    return trim.TrimmedBody.Shape.cut(trim.Shape)


def _selected_items():
    """The selection as (object, sub-element names) per object, in selection order; "" is the whole object."""
    # getSelectionEx drops a whole-object pick when a sub-element of the same object is picked too.
    doc = App.ActiveDocument
    items = {}
    for sel in Gui.Selection.getCompleteSelection():
        obj = sel.Object
        if doc is None or obj.Document.Name != doc.Name:
            continue
        items.setdefault(obj.Name, (obj, []))[1].extend(sel.SubElementNames or ("",))
    return [(obj, tuple(subs)) for obj, subs in items.values()]


def _picked_point(obj, sub):
    """The global point picked on the sub-element ``sub`` of ``obj`` in the selection, or None."""
    try:
        for sel in Gui.Selection.getSelectionEx("*"):
            if sel.Object != obj:
                continue
            for name, point in zip(sel.SubElementNames, sel.PickedPoints):
                if name == sub:
                    return point
    except Exception:
        pass
    return None


def piece_problem(fp, obj):
    """Why ``obj`` is no piece ``fp`` (None while creating) can be made on, bent or not; None when it is one."""
    if not (is_profile(obj) or is_trimmedbody(obj) or is_extrudedcutout(obj)):
        return translate("MaxProFrame", "{} is not a profile").format(obj.Label)
    if fp is not None and fp in _trim_chain(obj):
        return translate("MaxProFrame", "{} cannot trim itself").format(obj.Label)
    return None


def trimmed_body_problem(fp, obj):
    """Why ``obj`` cannot be the body trimmed by ``fp`` (None while creating), or None when it can."""
    return piece_problem(fp, obj) or bent_problem(obj)


def _bent_body_problem(obj, joint):
    """Why a ``joint`` cannot trim ``obj`` for being bent; None when it can: Extend Cut takes its straight ends."""
    return miter_problem(obj) if joint == "Extend Cut" else bent_problem(obj)


def make_target_joint(
    body: "App.DocumentObject | str",
    target: "tuple",
    joint: str,
    *,
    doc: "App.Document | None" = None,
) -> "App.DocumentObject":
    """A ``joint`` trim of ``body`` against ``target``, placed in the body's own container.

    ``body``: the piece to trim (a profile, or a trim, cutout or drill hole made from one) or its Name in ``doc`` (by
    default the active document); the target Name is looked up in the document of the body. ``target`` is (object or
    its Name, face names): one face ("Face3", ("Face3",), or a path such as "Box.Face3" into a Part or link), or none
    (()) for a whole profile. ``joint``: one of JOINTS. ValueError, before anything is made, for a Name in no object,
    a body that is no profile, a bent target of an End Miter, or of an Extend Cut without one of its faces, a bent body an
    Extend Cut cannot take (one over a single arc, or with holes or cutouts) or of another joint, a sub-element that is no
    face of the target, an unknown joint (the message names the valid ones) or a bent body whose ends are already cut
    against the target. An Extend Cut of a bent body takes the end that is not cut against the target yet, and keeps it
    (KeepEnd).
    No transaction, no recompute.
    """
    body = resolve_object(body, doc)
    problem = piece_problem(None, body) or _bent_body_problem(body, joint)
    if problem is not None:
        raise ValueError(problem)
    target_obj, faces = target
    target_obj = resolve_object(target_obj, body.Document)
    faces = [faces] if isinstance(faces, str) else list(faces)
    if joint == "End Miter":
        refuse_bent(target_obj)
    problem = whole_bent_problem(target_obj, faces) if joint == "Extend Cut" else None
    if problem is not None:
        raise ValueError(problem)
    target = (target_obj, [check_subelement(target_obj, face, "Face") for face in faces])
    check_choice(joint, JOINTS, "joint")
    keep_end = AUTO
    if joint == "Extend Cut" and is_chain(_base_profile(body)) and _can_be_judged(body, target_obj):
        again, keep_end = _already_cut(body, target, joint)
        if again:
            raise ValueError(_already_cut_message(body))
        if keep_end == AUTO:
            keep_end = _auto_end(_unmade_trim(body, joint), (target[0], tuple(target[1]) or ("",)))
    obj = body.Document.addObject("Part::FeaturePython", f"{body.Name}_Tr")
    # The tree shows the profile it trims, e.g. Profile_TC40x40x1.5_001_Tr.
    obj.Label = f"{body.Label}_Tr"
    place_in_container_of(obj, body)
    TrimmedProfile(obj)
    if getattr(obj, "ViewObject", None) is not None:
        ViewProviderTrimmedProfile(obj.ViewObject)
    obj.TrimmedBody = body
    # A link to a whole object is stored with an empty sub-element name.
    obj.TrimmingBoundary = [(target[0], tuple(target[1]) or ("",))]
    obj.TrimmedProfileType = joint
    obj.KeepEnd = keep_end
    return obj


def make_extend_cut_profile(
    body: "App.DocumentObject | str", target: "tuple", gap: float = 0.0, *, doc: "App.Document | None" = None
) -> "App.DocumentObject":
    """Extend Cut of ``body`` up to ``target`` (a face or a whole profile), ``gap`` mm short of it.

    ``body``, ``target``, ``doc`` and the ValueError before anything is made: see make_target_joint. No transaction,
    no recompute.
    """
    obj = make_target_joint(body, target, "Extend Cut", doc=doc)
    obj.TrimGap = gap
    return obj


def _can_be_judged(body, target):
    """Whether which end of ``body`` goes to ``target`` can be told before a recompute: both were recomputed since the
    last change of what they are made from, the targets of the trims of ``body`` included, and none of those is in error.
    A trim of it just made may wait for its recompute: its KeepEnd tells its end."""
    chain = list(_trim_chain(body))
    sources = {*body.OutListRecursive, target, *target.OutListRecursive, chain[-1]} - set(chain[:-1])
    return all(link.isValid() for link in chain) and not any("Touched" in obj.State for obj in sources)


def _already_cut(body, target, joint):
    """(whether the trim chain of ``body`` already has the ``joint`` trim against ``target`` (object, face names) a new
    one would be, the KeepEnd the new one needs).

    A target is the same whatever face of it was picked, whole or as a trim built on it: the profile end
    it cuts is the same. Not for a straight piece from one leg of a bent target to another: each face is one target.
    Both ends of a bent piece may be cut against one target: when Auto would cut the same one again, the other one is cut
    if it is in a straight run.
    """
    faces = tuple(target[1]) or ("",)
    cuts = [
        (link, tuple(subs))
        for link in _trim_chain(body)
        if is_trimmedbody(link) and getattr(link, "TrimmedProfileType", None) == joint
        for boundary, subs in getattr(link, "TrimmingBoundary", None) or ()
        if boundary is not None and _related(boundary, target[0])
    ]
    if not is_chain(_base_profile(body)):
        by_face = joint == "Extend Cut" and is_bent(_profile_of(target[0]))
        return any(not by_face or subs == faces for _, subs in cuts), AUTO
    kept = _kept_ends([link for link, _ in cuts])
    if len(kept) > 1:
        return True, AUTO
    trim = _unmade_trim(body, joint)
    try:
        # Its ends are those of the profile, whatever trims are under a trim.
        start, choosable = trim.Proxy.kept_end(trim, (target[0], faces), AUTO)
        if start not in kept:
            return False, AUTO
        other = trim.Proxy._cut_member(body).ends[0 if start else 1]
        return not (choosable and other.edges), END if start else START
    except Exception:  # The recompute of the trim says what is wrong.
        return False, AUTO


def _kept_ends(cuts):
    """The ends (True: the start) the trims ``cuts`` keep; of one that cannot be read, being in error, its KeepEnd."""
    kept = set()
    for link in cuts:
        try:
            kept.add(link.Proxy.kept_end(link)[0])
        except Exception:
            kept.add({START: True, END: False}.get(getattr(link, "KeepEnd", AUTO)))
    return kept - {None}


def _already_cut_message(body):
    profile = _base_profile(body) or body
    return translate("MaxProFrame", "{} is already cut against this target").format(profile.Label)


def _unmade_trim(body, joint, gap=0.0):
    """What kept_end and auto_goes_through read of a ``joint`` trim of ``body``, without making it."""
    return SimpleNamespace(
        Proxy=TrimmedProfile.__new__(TrimmedProfile),
        Document=body.Document,
        Name="",
        TrimmedBody=body,
        TrimmedProfileType=joint,
        TrimmingBoundary=(),
        TrimGap=SimpleNamespace(Value=gap),
    )


def _auto_end(trim, boundary):
    """The KeepEnd that holds the end ``trim`` cuts with Auto against ``boundary``, for a target moved later not to take
    the cut to the other end of a bent piece; AUTO when that end is in a bend or cannot be told, and on a straight one.
    """
    if trim.TrimmedProfileType != "Extend Cut" or not is_chain(_base_profile(trim.TrimmedBody)):
        return AUTO
    try:
        start = trim.Proxy.kept_end(trim, boundary, AUTO)[0]
        if not trim.Proxy._cut_member(trim.TrimmedBody).ends[1 if start else 0].edges:
            return AUTO
    except Exception:  # The recompute of the trim says what is wrong.
        return AUTO
    return START if start else END


def _held_end(trim):
    """The KeepEnd of the end the Extend Cut ``trim`` of a bent piece cuts, which it keeps when it is edited: also of one
    in error, saved on Auto. So does one of a straight piece to a bent target. AUTO on another one."""
    if trim.TrimmedProfileType != "Extend Cut" or not (
        is_chain(_base_profile(trim.TrimmedBody)) or is_bent(_profile_of(trim.TrimmingBoundary[0][0]))
    ):
        return AUTO
    ends = (getattr(trim, "KeepEnd", AUTO), saved_end(trim), _auto_end(trim, trim.TrimmingBoundary[0]))
    return next((end for end in ends if end != AUTO), AUTO)


def _end_taken(trim, target, keep_end):
    """Whether another trim of the piece of ``trim``, under or over it, cuts the end KeepEnd ``keep_end`` leaves to cut
    against ``target``."""
    others = [*_trim_chain(trim.TrimmedBody), *(link for link in trim.InListRecursive if trim in _trim_chain(link))]
    against = [
        link
        for link in others
        if getattr(link, "TrimmedProfileType", "") == "Extend Cut"
        and link.TrimmingBoundary
        and _related(link.TrimmingBoundary[0][0], target)
    ]
    return {START: True, END: False}.get(keep_end) in _kept_ends(against)


def _related(a, b):
    """Whether ``a`` and ``b`` are the same body or one is built on the other.

    A Folded Bar is built on the tubes it folds: a trim of one of them against the bar, or against anything made
    from the bar, would have the bar depend on itself.
    """
    return a in _trim_chain(b) or b in _trim_chain(a) or _folds(a, b) or _folds(b, a)


def _folds(obj, piece):
    """Whether ``obj`` is, or is made from, a Folded Bar folding a tube of the profile of ``piece``."""
    profile = base_profile(piece) if _alive(piece) else None
    if profile is None or not _alive(obj):
        return False
    try:
        objects = [obj, *obj.OutListRecursive]
    except Exception:
        return False
    return any(is_foldedbar(dep) and profile in _bar_profiles(dep) for dep in objects)


def _bar_profiles(bar):
    """The profiles of the tubes the Folded Bar ``bar`` folds, in its order."""
    return [base_profile(segment) for segment in bar.Segments if _alive(segment)]


def _folded_pairs(bar):
    """The (profile, profile) pairs meeting at a folded corner of ``bar``: not at the open corner of a closed frame."""
    try:
        chain = bar_chain(bar)
    except Exception:
        # The bar does not fold now: its tubes still meet in their order, one after the other.
        profiles = _bar_profiles(bar)
        return list(zip(profiles, profiles[1:]))
    return [(chain.segments[c.before].profile, chain.segments[c.after].profile) for c in chain.corners]


def fold_problem(body, target):
    """Why ``body`` cannot be cut against the object ``target``: they meet at a folded corner of a Folded Bar
    (folded_chain.cuts_at_folds, folded-miter S12), where the bar bends and keeps both. None when it can."""
    profile, other = base_profile(body), base_profile(target)
    if profile is None or other is None or profile == other:
        return None
    for bar in profile.InListRecursive:
        if not is_foldedbar(bar) or profile not in _bar_profiles(bar):
            continue
        for pair in _folded_pairs(bar):
            if {getattr(p, "Name", None) for p in pair} == {profile.Name, other.Name}:
                return translate("MaxProFrame", "{} cannot be cut at its folded corner with {}.").format(
                    profile.Label, other.Label
                )
    return None


def _profile_axis(obj):
    """The direction of the straight path of the profile under ``obj``, in the coordinates of its container.

    None for a bent piece or no profile: the recompute then judges the target.
    """
    profile = _base_profile(obj)
    if profile is None or bent_problem(profile) is not None:
        return None
    try:
        # Attachment does not follow containers: the profile keeps its path edge in its own coordinates,
        # as the recompute of the trim reads it, wherever the sketch is.
        edge = profile.Target[0].getSubObject(profile.Target[1][0])
    except Exception:
        return None
    if not isinstance(edge, Part.Edge) or not isinstance(edge.Curve, (Part.Line, Part.LineSegment)):
        return None
    axis = edge.Vertexes[-1].Point - edge.Vertexes[0].Point
    return axis.normalize() if axis.Length > TOLERANCE else None


def parallel_problem(body, target):
    """Why the face target ``target`` cannot reach ``body`` (its plane runs along the profile), or None.

    The same test as the recompute of the trim, with its tolerance, both seen in the container of ``body``.
    """
    obj, faces = target
    if not faces:
        return None
    axis = _profile_axis(body)
    face = in_frame_of(body, obj, obj.getSubObject(faces[0]))
    if axis is None or not isinstance(face, Part.Face):
        return None
    if abs(face_normal(face).dot(axis)) < TOLERANCE:
        return translate("MaxProFrame", "{} runs parallel to the target: it cannot reach it").format(body.Label)
    return None


def _edge_lines(obj, sub, shape=None):
    """Points along every edge of ``obj``, of its face ``sub`` or of ``shape`` (local to ``obj``), in document coordinates."""
    if shape is None:
        # getSubObject also knows faces Shape.getElement does not, e.g. a sketch's InternalFace1.
        shape = obj.getSubObject(sub) if sub else obj.Shape
    # Shapes are local to their container.
    group = obj.getParentGeoFeatureGroup()
    if group is not None:
        shape = shape.copy()
        shape.transformShape(group.getGlobalPlacement().toMatrix())
    return [edge.discretize(Deflection=HIGHLIGHT_DEFLECTION) for edge in shape.Edges]


def _button_id(button):
    """The int of a standard button, given as an int (FreeCAD) or as a PySide enum."""
    return int(getattr(button, "value", button))


def show_panel(panel):
    Gui.Control.showDialog(panel)
    Gui.Selection.addObserver(panel)
    # Told while the panel was made; Drill Hole has its warning apart, and an error goes first.
    for label in (getattr(panel.form, "warning_label", None), panel.form.message_label):
        if label is not None and label.text():
            bring_into_sight(label)


class ExtendCutTaskPanel:
    """One target (a planar face or a whole profile) and the profiles extended or cut up to its plane.

    ``selection`` items are (object, sub-element names): the first one is the target, the others
    are profiles. Clicks set the target first, then add whole profiles. With ``edited`` (an
    existing Extend Cut) the panel changes its target and gap. Other joints against one target
    reuse the panel: they set ``joint``, ``has_gap`` and the preview parameter and override the
    texts, the target rule and ``_make``.

    Without ``edited`` the trims are previewed live, like End Miter does: the preview objects are
    the trims OK keeps, all inside one transaction that Cancel aborts. With ``edited`` the edited trim
    itself is the preview, under the same Update automatically check box, inside the edit transaction;
    Cancel puts it back as it was. While the panel is open the target, the profiles and the pieces the
    previews cut off are drawn over the 3D view in their HIGHLIGHT_COLORS.

    While editing, the Gap takes a FreeCAD expression (Fx) bound to the trim's TrimGap; creating makes
    one preview per profile, so there the Gap is a plain field.

    Flip side keeps the other piece of the selected profiles when the target crosses them: their
    KeepEnd becomes the other end, or Auto again when that is the piece Auto keeps. On a bent profile the trim keeps the
    end Auto takes too (_auto_end), which is no side flipped.

    A click on a Folded Bar stands for its tube under the clicked point (``_from_bar``), and a trim of a
    tube of a bar is folded into the bar at once, its preview included (odd/tasks/folded-bar-tools.md).
    A cut that would have a bar depend on itself or cut a tube at its folded corner is refused.

    While the panel recomputes, FreeCAD's progress bar runs its timers, keys and clicks: they wait for the
    recompute to end (``_gate``), as an OCC boolean run inside it would wait forever for its threads
    (odd/tasks/panel-recompute-deadlock.md).
    """

    joint = "Extend Cut"
    has_gap = True
    # A target clicked on a Folded Bar is a face of the tube under the point: a click on a bend is refused.
    face_target = True
    # Remembered state of the "Update automatically" check box, and its value until first changed.
    auto_preview_param = "Extend Cut Auto Preview"
    auto_preview_default = True

    def texts(self):
        """The translated texts of the panel, by role."""
        return {
            "title": translate("MaxProFrame", "Extend / Cut"),
            "edit_title": translate("MaxProFrame", "Edit Extend / Cut"),
            "hint": translate("MaxProFrame", "Click the profiles to extend or cut. Ctrl+click drops one."),
            "edit_hint": translate("MaxProFrame", "Click a face to change the target."),
            "no_target": translate("MaxProFrame", "Click a face, or select a profile in the tree."),
            "pick_target": translate("MaxProFrame", "Click the new target face, or select a profile in the tree."),
            "missing_target": translate("MaxProFrame", "Select the target face or profile."),
            "missing_profiles": translate("MaxProFrame", "Select the profiles to extend or cut."),
        }

    def __init__(self, selection=(), edited=None):
        ui_file = os.path.join(UIPATH, "extend_cut.ui")
        self.form = keep_alive_until_destroyed(load_form(ui_file))
        # FreeCAD may close the dialog without OK, Cancel or closed(): the form is then deleted.
        self.form.destroyed.connect(self._form_gone)
        self._translate_form()
        self.form.remove_button.setIcon(QtGui.QIcon(os.path.join(ICONPATH, "list-remove.svg")))
        self.form.remove_button.clicked.connect(self.remove_selected)
        self.form.flip_button.clicked.connect(self.flip_selected)
        self.form.change_target_button.toggled.connect(self._on_change_target_toggled)
        self.form.profiles_list.itemDoubleClicked.connect(self._flip_item)
        # Flip side acts on the selected rows: without one it has nothing to do.
        self.form.profiles_list.itemSelectionChanged.connect(self._update_flip_button)
        self._update_flip_button()
        if not self.has_gap:
            self.form.gap_label.hide()
            self.form.sb_gap.hide()

        self.edited = edited
        # Apply and continue of the dialog's button row, once FreeCAD gives it, and whether it made trims.
        self._apply_button = None
        self._applied = False
        self.target = None
        self.profiles = []
        # Profile name -> START or END; a profile not in it keeps the Auto piece.
        self.keep_ends = {}
        # The end an edited trim of a bent piece keeps, whatever its target: only Flip side changes it.
        self._held = AUTO
        # Whether the target of the edited trim was picked again, by the link it has.
        self._again = False
        self._closed = False
        self._syncing = False
        # Held while the panel recomputes: the previews, highlights, clicks and buttons asked for meanwhile wait.
        self._gate = RecomputeGate(self._active)
        self.doc = App.ActiveDocument
        # Live preview: profile name -> _Preview, and what it shows (see _wanted).
        self._previews = {}
        self._previewed = ()
        # Preview trim name -> the piece it cuts off its body, in the body's coordinates.
        self._discarded = {}
        self._transaction_open = False
        # Message area: what the last change explained, then the last preview or OK failure.
        self._messages = []
        self._error = ""
        # (scene, node) drawing the highlights.
        self._overlay = None
        # Clicks and Gap edits fire one by one: the preview waits this long for the next one.
        self._preview_timer = QtCore.QTimer()
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(GAP_DELAY_MS)
        self._preview_timer.timeout.connect(self._update_preview)
        messages = []
        if edited is not None:
            self.doc = edited.Document
            self.form.setWindowTitle(self.texts()["edit_title"])
            self.form.hint_label.setText(self.texts()["edit_hint"])
            self.form.remove_button.hide()
            # While editing every click already changes the target.
            self.form.change_target_button.hide()
            obj, subs = edited.TrimmingBoundary[0]
            self.target = (obj, tuple(sub for sub in subs if sub))
            self.profiles = [edited.TrimmedBody]
            self.form.sb_gap.setValue(edited.TrimGap.Value)
            self._gap_shown = self.form.sb_gap.value()
            keep_end, self._held = getattr(edited, "KeepEnd", AUTO), _held_end(edited)
            if keep_end != AUTO and self._held == AUTO:
                self.keep_ends[edited.TrimmedBody.Name] = keep_end
            # The values Cancel puts back, also when undo is disabled.
            self._edit_before, self._whole_before = self._edit_values(edited), getattr(edited, WHOLE_ENDS, False)
            self._edit_expressions = expressions_of(edited, ("TrimGap",))
            if self.has_gap and hasattr(edited, "TrimGap"):
                bind(self.form.sb_gap, edited, "TrimGap")
            # One that asks for its side shows the piece OK leaves, not its last shape.
            asked = asks_side(edited)
            self._previewed = () if asked else self._wanted()
            # The expression editor (Fx) changes the edited trim at once: inside the edit transaction.
            self._open_edit_transaction()
        elif selection:
            for obj, subs, problem in self._picks(*selection[0], None, True):
                messages += [problem] if problem else self._set_target(obj, subs)
            for picked, picked_subs in selection[1:]:
                for obj, _subs, problem in self._picks(picked, picked_subs, None, False):
                    messages += [problem] if problem else self._add_profile(obj)
        self._show(messages)
        self.form.sb_gap.valueChanged.connect(self._changed)
        # Editing previews like creating: the same remembered check box for this joint.
        auto_update = get_param_group().GetBool(self.auto_preview_param, self.auto_preview_default)
        self.form.cb_auto_update.setChecked(auto_update)
        self.form.cb_auto_update.toggled.connect(self._on_auto_update_toggled)
        if edited is None:
            self._update_preview()
        else:
            self._error = _failures([edited])  # Why it is in error, if it is.
            self._show_messages()
            self._show_status()
            if self._error:
                self._select_unclear()
            if asked:
                self.form.profiles_list.item(0).setSelected(True)  # For Flip side.
                self._update_preview()
        self._draw_highlights()

    def _translate_form(self):
        """Designer strings are not in the catalog: set their translations here."""
        form = self.form
        for setter, text in (
            (form.setWindowTitle, self.texts()["title"]),
            (form.groupBox_target.setTitle, translate("MaxProFrame", "Target")),
            (form.groupBox_profiles.setTitle, translate("MaxProFrame", "Profiles")),
            (form.hint_label.setText, self.texts()["hint"]),
            (form.change_target_button.setText, translate("MaxProFrame", "Change target")),
            (form.remove_button.setText, translate("MaxProFrame", "Remove")),
            (form.flip_button.setText, translate("MaxProFrame", "Flip side")),
            (form.gap_label.setText, translate("MaxProFrame", "Gap")),
            (
                form.colors_label.setText,
                translate("MaxProFrame", "Target in orange, profiles in blue, discarded pieces in red."),
            ),
            (form.groupBox_preview.setTitle, translate("MaxProFrame", "Preview")),
            (form.cb_auto_update.setText, translate("MaxProFrame", "Update automatically")),
        ):
            setter(text)

    def _target_faces(self, obj, subs):
        """(faces of ``obj`` the target keeps, problem): its first face, or none for a whole profile."""
        faces = [sub for sub in subs if sub]
        if faces:
            # A click inside a closed sketch picks its inner face: the guide sketch is never a target.
            if obj.isDerivedFrom("Sketcher::SketchObject"):
                return (), translate("MaxProFrame", "{}: a sketch cannot be the target").format(obj.Label)
            face = obj.getSubObject(faces[0])
            if not isinstance(face, Part.Face):
                return (), translate("MaxProFrame", "{}: {} is not a face").format(obj.Label, faces[0])
            if not is_flat_face(face):
                return (), translate("MaxProFrame", "{}: {} is not a planar face").format(obj.Label, faces[0])
            return tuple(faces[:1]), None
        return (), whole_bent_problem(obj, ()) or piece_problem(None, obj)

    def _picks(self, obj, subs, point, target):
        """[(object, sub-element names, problem or None)] the pick of ``subs`` of ``obj`` at ``point`` stands for.

        A whole Folded Bar (selected in the tree: no face, no point) is no target: "Click a face of the folded
        bar."; as profiles it stands for the tubes at its free ends, a closed one for none and says why
        (odd/tasks/pending-followups.md, S4d). Any other pick is the one ``_from_bar`` gives.
        """
        if is_whole_bar(obj, next((sub for sub in subs if sub), ""), point):
            if target:
                return [(None, (), whole_bar_target_message())]
            tubes, problem = free_end_tubes(obj)
            if problem is not None:
                return [(None, (), problem)]
            # A tube cut by a preview is the profile the preview stands for.
            return [(self._profile_of(tube), ("",), None) for tube in tubes]
        return [self._from_bar(obj, subs, point, target)]

    def _from_bar(self, obj, subs, point, target):
        """(object, sub-element names, problem or None) the pick of ``subs`` of ``obj`` at ``point`` stands for.

        On a Folded Bar it is the tube under the point (``folded_bar.segment_at``; without a point, the one picked in
        the selection, else the center of the sub-element): a target face is that tube's own face, refused on a bend;
        a profile to cut, or a whole-profile target, is the tube under the point or the nearest one. A pick on
        anything else stands for itself.
        """
        if not is_foldedbar(obj):
            return obj, subs, None
        sub = next((sub for sub in subs if sub), "")
        if point is None:
            point = _picked_point(obj, sub)
        pick = segment_at(obj, sub, point, nearest=not (target and self.face_target))
        if pick.reason is not None:
            return None, (), pick.reason
        # A tube cut by a preview is the profile the preview stands for.
        return self._profile_of(pick.tip), (pick.face or "",), None

    def _set_target(self, obj, subs):
        """Make ``obj``, with the faces _target_faces keeps, the target; return the problems."""
        faces, problem = self._target_faces(obj, subs)
        if problem is not None:
            return [problem]
        if any(_related(obj, profile) for profile in self.profiles):
            return [translate("MaxProFrame", "{} cannot trim itself").format(obj.Label)]
        keep_ends = {}
        for profile in self.profiles:
            problem = fold_problem(profile, obj)
            if problem is not None:
                return [problem]
            again, keep_end = _already_cut(profile, (obj, faces), self.joint)
            if self.edited is None and again:
                return [_already_cut_message(profile)]
            if self.edited is not None and _end_taken(self.edited, obj, self._held):
                return [_already_cut_message(profile)]
            keep_ends[profile.Name] = AUTO if again or self._held != AUTO else keep_end
            problem = parallel_problem(profile, (obj, faces))
            if problem is not None:
                return [problem]
        if self.target != (obj, faces):
            # A side flipped for the old target means nothing for the new one: the profiles go back to Auto, or to the
            # end that is not cut against it yet; an edited trim of a bent piece keeps its end (_held).
            self.keep_ends = {name: keep for name, keep in keep_ends.items() if keep != AUTO}
        self.target = (obj, faces)
        # The same link picked again names what is there now, of a target that is or was bent.
        kept = getattr(self.edited, TARGET_PLACE, None) or self.edited is not None and is_bent(_profile_of(obj))
        self._again = bool(kept) and self.edited.TrimmingBoundary == [self._boundary()]
        if self._again:
            pick_target(self.edited)
            self._previewed = ()
        return []

    def set_target(self, obj, subs=()):
        self._show(self._set_target(obj, subs))
        self._changed()

    def _add_profile(self, obj):
        """List ``obj`` as a profile to extend or cut; return the problems."""
        if _base_profile(obj) is None:
            return [translate("MaxProFrame", "{} is not a profile").format(obj.Label)]
        problem = _bent_body_problem(obj, self.joint)
        if problem is not None:
            return [problem]
        if self.target is not None and _related(obj, self.target[0]):
            return [translate("MaxProFrame", "{} cannot trim itself").format(obj.Label)]
        problem = fold_problem(obj, self.target[0]) if self.target is not None else None
        if problem is not None:
            return [problem]
        again, keep_end = _already_cut(obj, self.target, self.joint) if self.target is not None else (False, AUTO)
        if again:
            return [_already_cut_message(obj)]
        problem = parallel_problem(obj, self.target) if self.target is not None else None
        if problem is not None:
            return [problem]
        if obj not in self.profiles:
            self.profiles.append(obj)
            if keep_end != AUTO:
                self.keep_ends[obj.Name] = keep_end
        return []

    def _boundary(self):
        """The TrimmingBoundary item of the target."""
        return self.target[0], self.target[1] or ("",)

    def _keep_end(self, profile):
        """The KeepEnd of the trim of ``profile``: the side flipped or held, else the end Auto takes (_auto_end)."""
        if self._held != AUTO:
            return self._held
        trim = self.edited if self.edited is not None else _unmade_trim(profile, self.joint)
        return self.keep_ends.get(profile.Name) or _auto_end(trim, self._boundary())

    def _is_flipped(self, profile):
        """Whether the trim of ``profile`` cuts another end than Auto."""
        if self._held == AUTO or self.target is None:
            return profile.Name in self.keep_ends
        if is_chain(_base_profile(profile)):
            return _auto_end(self.edited, self._boundary()) not in (AUTO, self._held)
        try:
            return self.edited.Proxy.kept_end(self.edited, self._boundary(), AUTO)[0] != (self._held == START)
        except Exception:  # The recompute of the trim says what is wrong.
            return False

    def remove_selected(self):
        if self._gate.wait(self.remove_selected):
            return
        rows = {self.form.profiles_list.row(item) for item in self.form.profiles_list.selectedItems()}
        self.profiles = [obj for row, obj in enumerate(self.profiles) if row not in rows]
        self._show([])
        self._changed()

    def flip_selected(self):
        """Keep the other piece of every selected profile."""
        rows = sorted(self.form.profiles_list.row(item) for item in self.form.profiles_list.selectedItems())
        self._flip([self.profiles[row] for row in rows if row < len(self.profiles)])

    def _auto_unclear(self, profile):
        """Whether Auto is an error for ``profile`` that Flip side solves: its trim would go through the target."""
        trim = _unmade_trim(profile, self.joint, self.form.sb_gap.value() if self.has_gap else 0.0)
        try:
            return self.joint == "Extend Cut" and trim.Proxy.auto_goes_through(trim, self._boundary())
        except Exception:
            return False  # Another error, told by the preview.

    def _flip_item(self, item):
        row = self.form.profiles_list.row(item)
        if 0 <= row < len(self.profiles):
            self._flip([self.profiles[row]])

    def _flip(self, profiles):
        if not profiles or not self._active() or self._gate.wait(partial(self._flip, profiles)):
            return
        if self.target is None:
            self._show([self.texts()["missing_target"]])
            return
        if self.edited is None and not self._previews_cover(profiles):
            # Which piece Auto keeps comes from the trims: build them even with Update automatically unchecked.
            self._update_preview(force=True)
        boundary = self._boundary()
        # One profile that asks for its side leaves all of them without a preview.
        unclear = any(self._auto_unclear(profile) for profile in self.profiles if profile.Name not in self.keep_ends)
        messages = []
        for profile in profiles:
            trim = self.edited if self.edited is not None else self._shown(profile)
            if trim == profile and (is_chain(_base_profile(profile)) or unclear):
                # Auto may take an end that cannot be cut, which leaves no preview: the other one can still be chosen.
                trim = _unmade_trim(profile, self.joint)
            elif not is_trimmedbody(trim):
                messages.append(self._error or self.texts()["missing_target"])
                continue
            keep_end = self.keep_ends.get(profile.Name, self._held)
            try:
                auto_start, choosable = trim.Proxy.kept_end(trim, boundary, AUTO)
                # The end kept of a bent piece may not meet the target any more: that of Auto does.
                moved = keep_end == (END if auto_start else START)
                choosable = choosable or moved and (self._held != AUTO or is_chain(_base_profile(profile)))
                kept_start = auto_start != (choosable and moved)
            except Exception as error:
                messages.append(f"{profile.Label}: {error}")
                continue
            if not choosable:
                messages.append(
                    translate(
                        "MaxProFrame", "{}: the target does not cross the profile, there is no side to choose."
                    ).format(profile.Label)
                )
            elif self._held != AUTO:
                flipped = END if kept_start else START
                if _end_taken(self.edited, self.target[0], flipped):
                    messages.append(_already_cut_message(profile))
                else:
                    self._held = flipped
            elif (not kept_start) == auto_start and not self._auto_unclear(profile):
                self.keep_ends.pop(profile.Name, None)
            else:
                self.keep_ends[profile.Name] = START if not kept_start else END
        self._show(messages)
        for profile in profiles:
            if profile in self.profiles:
                self.form.profiles_list.item(self.profiles.index(profile)).setSelected(True)
        self._changed()
        # A button press is one deliberate change: the preview follows it at once.
        self._preview_timer.stop()
        self._update_preview()

    def _on_change_target_toggled(self, checked):
        """Change target armed: the next click picks the target instead of adding a profile."""
        if self._active():
            # Only the target text changes: the messages and the preview error stay.
            self._show_target()

    def _picking_target(self):
        return self.form.change_target_button.isChecked()

    def _set_picking(self, picking):
        """Arm or disarm Change target without its toggle redrawing the panel: the caller does."""
        button = self.form.change_target_button
        blocked = button.blockSignals(True)
        try:
            button.setChecked(picking)
        finally:
            button.blockSignals(blocked)

    def _update_flip_button(self):
        self.form.flip_button.setEnabled(bool(self.form.profiles_list.selectedItems()))

    def _previews_cover(self, profiles):
        return all(name in self._previews and _alive(self._previews[name].obj) for name in (p.Name for p in profiles))

    def _show(self, messages):
        """Show the target, the profiles, ``messages`` and the preview state."""
        self.profiles = [obj for obj in self.profiles if _alive(obj)]
        names = {obj.Name for obj in self.profiles}
        self.keep_ends = {name: keep for name, keep in self.keep_ends.items() if name in names}
        self._show_target()
        self.form.profiles_list.clear()
        for obj in self.profiles:
            text = f"{obj.Label} ({obj.Name})"
            if self._is_flipped(obj):
                text = translate("MaxProFrame", "{}, side flipped").format(text)
            self.form.profiles_list.addItem(text)
        self._update_flip_button()
        self._messages = list(messages)
        self._error = ""
        self._show_messages()
        self._show_status()

    def _show_target(self):
        """Show the target, or what to click; a lost target also disarms Change target."""
        if self.target is not None and not _in_document(self.target[0]):
            self.target = None
        if self.target is None:
            # Any click picks the target now: nothing is left to change.
            self._set_picking(False)
            text = self.texts()["no_target"]
        elif self._picking_target():
            text = self.texts()["pick_target"]
        else:
            obj, faces = self.target
            text = " ".join([f"{obj.Label} ({obj.Name})", *faces])
        self.form.target_label.setText(text)
        self.form.change_target_button.setEnabled(self.target is not None)

    def _show_messages(self):
        label, text = self.form.message_label, "\n".join(self._messages + ([self._error] if self._error else []))
        new = text and text != label.text()
        label.setText(text)
        if new:
            bring_into_sight(label, editing=True)

    def _select_unclear(self):
        """Select the profiles that ask for their side, for the Flip side the error names, while no row is selected: a
        selection is never changed, whoever made it."""
        if self.form.profiles_list.selectedItems():
            return
        for row, profile in enumerate(self.profiles):
            if profile.Name not in self.keep_ends and self._auto_unclear(profile):
                self.form.profiles_list.item(row).setSelected(True)

    def _show_status(self):
        if self._previewed != self._wanted():
            text = translate("MaxProFrame", "Pending changes")
        elif self._previews or self.edited is not None:
            text = translate("MaxProFrame", "Preview updated")
        else:
            text = translate("MaxProFrame", "No preview")
        self.form.status_label.setText(text)
        self._enable_apply()

    def _wanted(self):
        """What the preview must show for the current target, profiles and Gap; () for nothing."""
        if self.target is None or not self.profiles:
            return ()
        obj, faces = self.target
        gap = round(self.form.sb_gap.value(), 6) if self.has_gap else 0.0
        keep_ends = tuple(self.keep_ends.get(profile.Name, AUTO) for profile in self.profiles)
        return (obj.Name, faces), tuple(profile.Name for profile in self.profiles), gap, keep_ends, self._held

    def _changed(self, *args):
        """The target, the profiles or the Gap changed: redraw, and preview once changes pause."""
        if not self._active():
            return
        self._show_status()
        self._preview_timer.start()
        # Never change the 3D view during FreeCAD's selection observer dispatch.
        QtCore.QTimer.singleShot(0, self._draw_highlights)

    def _on_auto_update_toggled(self, checked):
        get_param_group(writable=True).SetBool(self.auto_preview_param, checked)
        self._update_preview()

    def _update_preview(self, *args, force=False):
        """Make the preview match the panel when Update automatically is checked (or ``force``).

        While editing, the edited trim itself is the preview. Asked for while the panel recomputes, it runs right
        after the recompute, not dropped.
        """
        if not self._active() or self._gate.wait(self._forced_preview if force else self._update_preview):
            return
        with self._gate.hold():
            if (force or self.form.cb_auto_update.isChecked()) and self._previewed != self._wanted():
                if self.edited is not None:
                    self._preview_edit()
                else:
                    self._rebuild_preview()
        if not self._closed:
            self._show_status()
            if self._error:
                self._select_unclear()

    def _forced_preview(self):
        self._update_preview(force=True)

    def _rebuild_preview(self):
        """Update the preview trims; when one fails, discard the whole preview and show why."""
        # Taken before the recompute: a value typed during it is not previewed yet.
        shown = self._wanted()
        gap = self.form.sb_gap.value()
        wanted = {obj.Name: obj for obj in self.profiles} if shown else {}
        if not self._transaction_open:
            # The trims live in the document of the profiles they cut.
            if self.profiles:
                self.doc = self.profiles[0].Document
            self.doc.openTransaction(f"Make {self.joint}")
            self._transaction_open = True
        self._error = ""
        # Removing a selected preview notifies the observer: it is not a user deselection.
        self._syncing = True
        try:
            for name in [name for name in self._previews if name not in wanted]:
                self._drop_preview(name)
            for name, profile in wanted.items():
                preview = self._previews.get(name)
                keep_end = self._keep_end(profile)
                if preview is None or not _alive(preview.obj):
                    visibility = [(body, body.ViewObject.Visibility) for body in _trim_chain(profile)]
                    obj = self._make(profile, gap)
                    obj.KeepEnd = keep_end
                    self._previews[name] = _Preview(obj, profile, visibility)
                else:
                    self._retarget(preview.obj, gap, keep_end)
            # A trim that fails to recompute does not raise: its status tells.
            self.doc.recompute()
            self._error = _failures(preview.obj for preview in self._previews.values())
            if not self._error:
                self._discarded = self._cut_off_pieces()
        except Exception as error:
            self._error = str(error)
        finally:
            self._syncing = False
        if self._error:
            self._discard_preview()
        else:
            self._previewed = shown
        self._show_messages()
        self._draw_highlights()

    @staticmethod
    def _edit_values(obj):
        """(boundary, gap, KeepEnd or None when missing, TARGET_PLACE, CUT_PATH) of the trim ``obj``."""
        gap = obj.TrimGap.Value if hasattr(obj, "TrimGap") else 0.0
        return (
            list(obj.TrimmingBoundary),
            gap,
            getattr(obj, "KeepEnd", None),
            getattr(obj, TARGET_PLACE, None),
            getattr(obj, CUT_PATH, ""),
        )

    def _open_edit_transaction(self):
        if not self._transaction_open:
            self.edited.Document.openTransaction(f"Edit {self.joint}")
            self._transaction_open = True

    def _preview_edit(self):
        """Apply the panel to the edited trim inside the edit transaction, and show what it cuts off."""
        doc = self.edited.Document
        # Taken before the recompute: a value typed during it is not previewed yet.
        shown = self._wanted()
        self._open_edit_transaction()
        self._error = ""
        self._discarded = {}
        try:
            keep_end = self._keep_end(self.edited.TrimmedBody)
            self._retarget(self.edited, self.form.sb_gap.value(), keep_end)
            doc.recompute()
            self._error = _failures([self.edited])
            if not self._error:
                self._discarded = self._cut_off_pieces()
        except Exception as error:
            self._error = str(error)
        self._previewed = shown
        self._show_messages()
        self._draw_highlights()

    def _restore_edit(self):
        """Put the edited trim back as it was when the panel opened, even with undo disabled.

        The panel values are then no longer shown by the trim: the preview applies them again on the next update.
        """
        with self._gate.hold():
            self._put_back_edit()

    def _put_back_edit(self):
        doc = self.doc
        obj = self.edited
        if getattr(obj, "Removing", False) or not _in_document(obj):
            # The trim was deleted: the deletion closes the panel from inside removeObject, while its
            # dialog is destroyed. Aborting would bring the trim back and a recompute there crashes
            # FreeCAD, so the document is left alone: the deletion stays in the open transaction.
            self._transaction_open = False
            self._discarded = {}
            self._previewed = ()
            return
        aborted = self._transaction_open and _alive_document(doc)
        if aborted:
            try:
                doc.abortTransaction()
            except Exception:
                pass
        self._transaction_open = False
        self._discarded = {}
        self._previewed = ()
        # Expressions first: one would drive the gap put back.
        expressions_restored = restore_expressions(obj, self._edit_expressions)
        leave_ends_whole(obj, self._whole_before)
        restored = self._edit_values(obj) != self._edit_before
        if restored:
            boundary, gap, keep_end, place, path = self._edit_before
            obj.TrimmingBoundary = boundary
            if hasattr(obj, "TrimGap"):
                obj.TrimGap = gap
            if keep_end is not None:
                obj.KeepEnd = keep_end
            elif hasattr(obj, "KeepEnd"):
                obj.KeepEnd = AUTO
            if hasattr(obj, TARGET_PLACE):
                setattr(obj, TARGET_PLACE, place)
            if hasattr(obj, CUT_PATH):
                setattr(obj, CUT_PATH, path)
        if aborted or restored or expressions_restored:
            doc.recompute()

    def _retarget(self, obj, gap, keep_end):
        """Point the trim ``obj`` at the target, ``gap`` and ``keep_end``; unchanged values are left alone, so not recomputed."""
        boundary = [(self.target[0], self.target[1] or ("",))]
        if obj.TrimmingBoundary != boundary:
            obj.TrimmingBoundary = boundary
        if obj is self.edited and gap == self._gap_shown:
            gap = self._edit_before[1]  # The field shows two decimals: not changed, it is as it was.
        # An expression drives the gap on its own: the field only shows its value.
        if self.has_gap and expression_of(obj, "TrimGap") is None and abs(obj.TrimGap.Value - gap) > 1e-9:
            obj.TrimGap = gap
        # A trim saved before KeepEnd existed gains it only when a side is chosen.
        if not hasattr(obj, "KeepEnd") and keep_end != AUTO:
            TrimmedProfile.add_keep_end(obj)
        if getattr(obj, "KeepEnd", AUTO) != keep_end:
            obj.KeepEnd = keep_end
        confirm_side(obj)
        if obj is self.edited:  # One saved before it is as a new one once it is changed.
            changed = self._edit_values(obj) != self._edit_before
            leave_ends_whole(obj, self._whole_before or changed and ends_whole_once_changed(obj))

    def _preview_trims(self):
        """The trims showing the panel: the edited one, or the previews."""
        if self.edited is not None:
            return [self.edited]
        return [preview.obj for preview in self._previews.values()]

    def _cut_off_pieces(self):
        """Preview trim name -> the piece it cuts off its body, for the previews that cut something.

        A piece that cannot be computed is only not drawn, with a warning: the trim itself is still valid.
        """
        pieces = {}
        for obj in self._preview_trims():
            try:
                piece = _cut_off_piece(obj)
            except Exception as error:
                App.Console.PrintWarning(
                    translate("MaxProFrame", "{}: the discarded piece cannot be shown: {}\n").format(obj.Label, error)
                )
                continue
            if not piece.isNull() and piece.Volume > DISCARDED_MIN_VOLUME:
                pieces[obj.Name] = piece
        return pieces

    def discarded(self):
        """(preview trim, piece it cuts off) of every preview that cuts something, while the panel is open."""
        if self._closed:
            return []
        found = []
        for obj in self._preview_trims():
            piece = self._discarded.get(obj.Name) if _alive(obj) else None
            if piece is not None:
                found.append((obj, piece))
        return found

    def _drop_preview(self, name):
        """Remove the preview of profile ``name`` and show the bodies it hid as they were before.

        Returns whether a Folded Bar folded it: the bar folds the piece under it again at the next recompute.
        """
        preview = self._previews.pop(name, None)
        if preview is None:
            return False
        folded = False
        if _alive(preview.obj):
            folded = any(is_foldedbar(obj) for obj in preview.obj.InList)
            # No bar may link a removed object: it gets the piece under the preview back first.
            release_piece(preview.obj)
            preview.obj.Document.removeObject(preview.obj.Name)
        for body, visible in preview.visibility:
            if _alive(body):
                body.ViewObject.Visibility = visible
        return folded

    def _discard_preview(self):
        """Abort the preview transaction; leftovers (undo disabled) are removed by hand."""
        with self._gate.hold():
            self._abort_preview()

    def _abort_preview(self):
        # Aborting deletes selected previews: those deselections are not the user's.
        self._syncing = True
        try:
            if self._transaction_open and _alive_document(self.doc):
                try:
                    self.doc.abortTransaction()
                except Exception:
                    pass
            self._transaction_open = False
            folded = False
            for name in list(self._previews):
                folded = self._drop_preview(name) or folded
            if folded and _alive_document(self.doc):
                # A bar given its tube back folds it again, as before the preview.
                self.doc.recompute()
        finally:
            self._syncing = False
        self._previewed = ()
        self._discarded = {}

    def _shown(self, profile):
        """What shows ``profile`` in the 3D view: the edited trim, its preview, or itself."""
        if self.edited is not None:
            return self.edited
        preview = self._previews.get(profile.Name)
        return preview.obj if preview is not None and _alive(preview.obj) else profile

    def highlights(self):
        """(object, face or "", TARGET or PROFILE) of everything highlighted while the panel is open."""
        if self._closed:
            return []
        found = []
        if self.target is not None and _alive(self.target[0]):
            obj, faces = self.target
            found.append((obj, faces[0] if faces else "", TARGET))
        for profile in self.profiles:
            shown = self._shown(profile)
            if _alive(shown):
                found.append((shown, "", PROFILE))
        return found

    def _draw_highlights(self):
        """Draw the edges of the target and of the profiles over the 3D view, each kind in its color.

        The overlay never touches the document or the view objects: their colors stay as they are. During a
        recompute of the panel it waits for it to end: the pieces to draw come from it.
        """
        if self._gate.wait(self._draw_highlights):
            return
        remove_overlay(self._overlay)
        self._overlay = None
        highlights = self.highlights()
        scene = scene_graph(self.doc) if highlights else None
        if scene is None:
            return  # Nothing to show, or no 3D view (offscreen or another view type).
        from pivy import coin

        lines_of = {kind: [] for kind in HIGHLIGHT_COLORS}
        for obj, sub, kind in highlights:
            lines_of[kind] += _edge_lines(obj, sub)
        for obj, piece in self.discarded():
            lines_of[DISCARDED] += _edge_lines(obj, "", piece)
        # An annotation is drawn over the shapes, so the highlights stay visible.
        node = coin.SoAnnotation()
        for kind, color in HIGHLIGHT_COLORS.items():
            lines = lines_of[kind]
            if not lines:
                continue
            points = [(point.x, point.y, point.z) for line in lines for point in line]
            group = coin.SoSeparator()
            base_color = coin.SoBaseColor()
            base_color.rgb.setValue(*color)
            style = coin.SoDrawStyle()
            style.lineWidth.setValue(HIGHLIGHT_WIDTH)
            coordinates = coin.SoCoordinate3()
            coordinates.point.setValues(0, len(points), points)
            line_set = coin.SoLineSet()
            line_set.numVertices.setValues(0, len(lines), [len(line) for line in lines])
            for child in (base_color, style, coordinates, line_set):
                group.addChild(child)
            node.addChild(group)
        scene.addChild(node)
        self._overlay = (scene, node)

    def _active(self):
        if self._closed:
            return False
        if self.form is None:
            self._form_gone()
            return False
        return True

    def _form_gone(self, *args):
        if not self._closed:
            self.closed()

    def _profile_of(self, obj):
        """The profile a preview trim of this session stands for, else ``obj`` itself."""
        for preview in self._previews.values():
            if preview.obj == obj:
                return preview.profile
        return obj

    def _still_selected(self, profile):
        """Whether ``profile`` or its preview keeps any entry in the selection."""
        shown = (profile, self._shown(profile))
        return any(selection.Object in shown for selection in Gui.Selection.getSelectionEx("*"))

    def addSelection(self, doc, obj, sub, other):
        if self._syncing or not self._active():
            return
        if self._gate.wait(partial(self.addSelection, doc, obj, sub, other)):
            # A click during a recompute of the panel: taken once it ends.
            return
        document = App.getDocument(doc)
        source = document.getObject(getattr(obj, "Name", obj)) if document else None
        if source is None:
            return
        # The preview hides its profile: a click on the preview stands for the profile.
        source = self._profile_of(source)
        targeting = self.edited is not None or self.target is None or self._picking_target()
        # A click on a Folded Bar stands for its tube under the clicked point, the whole bar for its free-end tubes.
        messages = []
        for picked, subs, problem in self._picks(source, (sub,), other, targeting):
            messages += self._take_pick(picked, subs, problem)
        self._show(messages)
        self._changed()

    def _take_pick(self, source, subs, problem):
        """Use one pick of a click as the target or a profile, as the panel waits for; return the problems."""
        if problem is not None:
            return [problem]
        if self.edited is not None or self.target is None:
            return self._set_target(source, subs)
        if self._picking_target():
            before = self.target
            messages = self._set_target(source, subs)
            # Picked: accepted without a problem, or the target changed (whatever the messages say).
            if not messages or self.target != before:
                # The target is picked: clicks add profiles again.
                self._set_picking(False)
            return messages
        if _ctrl_held() and source in self.profiles:
            # Ctrl+click toggles: a listed profile leaves the list.
            self.profiles.remove(source)
            return []
        return self._add_profile(source)

    def removeSelection(self, doc, obj, sub):
        # A profile leaves the list once nothing of it or its preview is selected (a Ctrl+click on a selected face).
        if self._syncing or not self._active() or self.edited is not None:
            return
        document = App.getDocument(doc)
        source = self._profile_of(document.getObject(getattr(obj, "Name", obj)) if document else None)
        if source in self.profiles and not self._still_selected(source):
            self.profiles.remove(source)
            self._show([])
            self._changed()

    def clearSelection(self, other):
        pass

    def closed(self):
        # FreeCAD can close the dialog without OK or Cancel (document closed, another dialog shown).
        self.clean()
        if self.edited is None:
            self._discard_preview()
        else:
            self._restore_edit()

    def clean(self):
        self._closed = True
        self._preview_timer.stop()
        self._gate.clear()
        remove_overlay(self._overlay)
        self._overlay = None
        try:
            Gui.Selection.removeObserver(self)
        except Exception:
            pass

    def _close_edit(self):
        if not _alive_document(self.doc):
            return
        gui_doc = Gui.getDocument(self.doc.Name)
        if gui_doc is not None and gui_doc.getInEdit() is not None:
            gui_doc.resetEdit()

    def reject(self):
        if self._gate.defer(self.reject):
            # Pressed during a recompute of the panel: Cancel runs once it ends.
            return False
        self.clean()
        if self.edited is not None:
            self._restore_edit()
            self._close_edit()
        else:
            self._discard_preview()
        return True

    def _missing(self):
        if self.target is None:
            return self.texts()["missing_target"]
        if not self.profiles:
            return self.texts()["missing_profiles"]
        return ""

    def _make(self, body, gap):
        """The joint of ``body`` against the target."""
        return make_extend_cut_profile(body, self.target, gap)

    def accept(self):
        if self._gate.defer(self.accept):
            # Pressed during a recompute of the panel: OK runs once it ends, with the values typed meanwhile.
            return False
        error = self._missing()
        if error and self._applied and self.target is None:
            # After Apply and continue, OK without a new target closes: nothing more to cut, no Undo step.
            self._discard_preview()
            self.clean()
            return True
        if error:
            self._show([error])
            return False
        gap = self.form.sb_gap.value()
        if self.edited is not None:
            # Whatever its recompute is asked meanwhile waits for it to end.
            with self._gate.hold():
                return self._accept_edit(gap)

        # OK keeps the current values even when the preview is out of date or a change is pending.
        self._preview_timer.stop()
        self._update_preview(force=True)
        if not self._error:
            # A preview already up to date is not recomputed again: it must still be valid.
            self._error = _failures(preview.obj for preview in self._previews.values())
        if self._error:
            # Nothing invalid is kept: the panel stays open with the error.
            self._discard_preview()
            self._show_messages()
            self._show_status()
            self._draw_highlights()
            return False
        self.doc.commitTransaction()
        self._transaction_open = False
        self._previews.clear()
        self.clean()
        return True

    def getStandardButtons(self):
        buttons = QtGui.QDialogButtonBox.Ok | QtGui.QDialogButtonBox.Cancel
        if self.edited is None:
            buttons |= QtGui.QDialogButtonBox.Apply
        return buttons

    def modifyStandardButtons(self, box):
        """Turn the Apply button of the dialog's button row into Apply and continue."""
        # The task view deletes the row when the dialog closes: no wrapper may outlive it.
        invalidate_wrapper_on_destroy(box)
        button = box.button(QtGui.QDialogButtonBox.Apply)
        if button is None:
            return
        invalidate_wrapper_on_destroy(button)
        button.setText(translate("MaxProFrame", "Apply and continue"))
        button.setToolTip(
            translate(
                "MaxProFrame",
                "Create these cuts in their own Undo step and keep the panel open with the same profiles: click "
                "the target of their other end.",
            )
        )
        button.destroyed.connect(self._apply_button_gone)
        self._apply_button = button
        self._enable_apply()

    def clicked(self, button):
        """A button of the dialog's row: Apply cuts and continues, OK and Cancel run on their own."""
        if _button_id(button) == _button_id(QtGui.QDialogButtonBox.Apply):
            self.apply_and_continue()

    def _apply_button_gone(self, *args):
        self._apply_button = None

    def _enable_apply(self):
        if self._apply_button is not None:
            self._apply_button.setEnabled(self.edited is None and not self._closed and not self._missing())

    def apply_and_continue(self, *args):
        """Create the trims as OK does, in their own Undo step, and keep the panel open for the other end.

        The profiles stay, each one now the trim just made, so the next cut is built on it; the target goes,
        and the next click sets it. Only while creating. Returns whether the trims were created.
        """
        if self.edited is not None or not self._active():
            return False
        if self._gate.defer(self._apply_deferred):
            return False
        error = self._missing()
        if error:
            self._show([error])
            return False
        self._preview_timer.stop()
        self._update_preview(force=True)
        if not self._active():
            # OK or Cancel pressed during that recompute closed the panel.
            return False
        if not self._error:
            self._error = _failures(preview.obj for preview in self._previews.values())
        if self._error:
            self._discard_preview()
            self._show_messages()
            self._show_status()
            self._draw_highlights()
            return False
        # A profile without a preview was not cut: it stays as it is.
        trims = [
            self._previews[profile.Name].obj if profile.Name in self._previews else profile for profile in self.profiles
        ]
        self.doc.commitTransaction()
        self._transaction_open = False
        self._applied = True
        self._previews.clear()
        self._previewed = ()
        self._discarded = {}
        # A side flipped for this target means nothing for the next one.
        self.keep_ends = {}
        self.profiles = trims
        self.target = None
        self._set_picking(False)
        self._show([])
        self._changed()
        return True

    def _apply_deferred(self):
        """Apply and continue pressed during a recompute, once it ends: the panel stays open."""
        self.apply_and_continue()
        return False

    def _accept_edit(self, gap):
        doc = self.edited.Document
        # OK keeps the current values even when a change is still pending.
        self._preview_timer.stop()
        self._open_edit_transaction()
        try:
            self._retarget(self.edited, gap, self._keep_end(self.edited.TrimmedBody))
            doc.recompute()
            error = _failures([self.edited])
        except Exception as exception:
            error = str(exception)
        if error:
            # Keep the panel open with the trim as it was before the panel opened; later Fx changes
            # go in a new edit transaction.
            self._restore_edit()
            self._open_edit_transaction()
            if self._again:
                pick_target(self.edited)
            self._show([error])
            self._select_unclear()
            self._draw_highlights()
            return False
        if (
            self._edit_values(self.edited) == self._edit_before
            and expressions_of(self.edited, ("TrimGap",)) == self._edit_expressions
        ):
            # Nothing changed in the end: no Undo step.
            try:
                doc.abortTransaction()
            except Exception:
                pass
            doc.recompute()
        else:
            doc.commitTransaction()
        self._transaction_open = False
        self._discarded = {}
        self.clean()
        self._close_edit()
        return True


class ExtendCutCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONPATH, "corner-end-trim.svg"),
            "CmdType": "AlterDoc",
            "MenuText": QT_TRANSLATE_NOOP("MaxProFrame_ExtendCut", "Extend / Cut"),
            "Accel": "M, E",
            "ToolTip": QT_TRANSLATE_NOOP(
                "MaxProFrame_ExtendCut",
                "<b>Extend / Cut</b><br><br>Select a target face or profile, then the profiles to extend or cut up to it.",
            ),
        }

    def IsActive(self):
        # Any selection opens the panel, which explains what it cannot use.
        return App.ActiveDocument is not None

    def Activated(self):
        show_panel(ExtendCutTaskPanel(_selected_items()))


add_command("MaxProFrame_ExtendCut", ExtendCutCommand())
