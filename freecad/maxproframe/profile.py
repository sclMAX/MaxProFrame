import cmath
import math

import FreeCAD as App
import FreeCADGui as Gui
import Part
from pivy import coin

from freecad.maxproframe._utils import (
    NOMINAL_K,
    add_custom_profile_link,
    bend_k_factor,
    get_readable_cutting_angles,
    is_circular_arc,
    is_profile_path,
    length_along_normal,
    longest_side,
    normalize_anchor,
    restore_custom_profile_link,
    restore_length,
)
from freecad.maxproframe.bent_axis import bent_ends
from freecad.maxproframe.custom_section_geometry import build_custom_section_face
from freecad.maxproframe.error_messages import axis_reached
from freecad.maxproframe.expression_fields import expression_of
from freecad.maxproframe.extrusions import (
    tslot20x20,
    tslot20x20_one_slot,
    tslot20x20_three_slot,
    tslot20x20_two_slot,
    tslot20x20_two_slot_opp,
    vslot20x20,
    vslot20x40,
    vslot20x60,
    vslot20x80,
)
from freecad.maxproframe.ff_tools import translate
from freecad.maxproframe.miter_geometry import MiterPlane
from freecad.maxproframe.profile_chain import JOIN_GAP, above, carried_up, chain_runs, edge_run, overlap
from freecad.maxproframe.version import __version__ as ff_version
from freecad.maxproframe.view_restore import restore_view

# Shape colour of a profile once made: the Create Profile panel, make_profile and a profile opened from a file saved
# without the GUI (view_restore) give it.
PROFILE_COLOR = (0.44, 0.47, 0.5)

# Anchor enumerations for path alignment (PropertyEnumeration; index 0,1,2 used in formulas)
ANCHOR_X = ("Left", "Center", "Right")
ANCHOR_Y = ("Bottom", "Center", "Top")


def anchor_shift(anchor_x, anchor_y, width, height):
    """(x, y) the anchor moves the section by in the profile's own frame: the section is drawn from (0, 0)."""
    ax = ANCHOR_X.index(anchor_x) if anchor_x in ANCHOR_X else 1
    ay = ANCHOR_Y.index(anchor_y) if anchor_y in ANCHOR_Y else 1
    return -width * ax / 2, -height * ay / 2


def section_shift(obj):
    """Where the anchor of the profile ``obj`` puts its section, as a vector local to the profile."""
    height = float(obj.ProfileHeight)
    # Round sections give their diameter as the height (see execute).
    width = height if obj.Family in ("Round Bar", "Pipe") else float(obj.ProfileWidth)
    anchor_x, anchor_y = getattr(obj, "AnchorX", None), getattr(obj, "AnchorY", None)
    return App.Vector(*anchor_shift(anchor_x, anchor_y, width, height), 0)


# Families whose section only exists in their catalog sizes, so width and height cannot be edited.
FIXED_SECTION_FAMILIES = (
    "V-Slot",
    "T-Slot",
    "T-Slot 3-Slots",
    "T-Slot 2-Slots",
    "T-Slot 2-Slots Opp",
    "T-Slot 1-Slot",
)

FLANGE_ANGLES = {
    "UPE": 4.57,
    "UPN": 4.57,
    "IPE": 8,
    "HEA": 8,
    "HEB": 8,
    "HEM": 8,
    "IPN": 8,
}

# Global variable for a 3D float vector (used in Profile class)
vec = App.Base.Vector

# Match the modeling tolerance when adjacent fillets leave no straight segment.
EDGE_EPSILON = 1e-7
# Roll (degrees) of a section below which it lies on its bending plane.
ROLL_EPSILON = 1e-7
# Share of its volume (section area by developed length) a bent solid may miss: more is a solid that failed.
VOLUME_TOLERANCE = 1e-3
# Distance (mm) within which the edges of two runs of a bent solid are one: that of FreeCAD's sewShape, or less.
SEW_TOLERANCE = 5e-7
# Distance (mm) from a face within which a point is on it.
SIDE_TOLERANCE = 1e-5
# Mean thickness (mm) above which what the tip of a beveled end shares with another run of its piece is not contact.
TIP_DEPTH = 0.025
# Sine below which a cut is square to the piece.
SQUARE_CUT = 1e-9
# Distance (mm) the two ends of a closed path are kept apart when they do not match.
JOINT_OPENING = 1e-3


def _line_if_distinct(start, end):
    if start.distanceToPoint(end) <= EDGE_EPSILON:
        return None
    return Part.makeLine(start, end)


def _compact_edges(*edges):
    return [edge for edge in edges if edge is not None]


def target_edge(obj):
    """The path edge of the profile ``obj``, or None when it has none that resolves."""
    try:
        return obj.Target[0].getSubObject(obj.Target[1][0])
    except Exception:
        return None


def bent_path(obj):
    """(runs, closed) of the path the profile ``obj`` is bent along, in the coordinates of its container.

    The runs (profile_chain.Run) go from end A to end B, without OffsetA and OffsetB: one for a profile on a circular
    arc, from the end of the arc to its start; those of its chain for a profile over several edges. ([], False) for a
    profile that is not bent. ValueError naming ``obj`` when its edges are no longer one tangent chain, or when it is
    not attached at its end A.
    """
    target = getattr(obj, "Target", None)
    was_bent = hasattr(obj, "BendRadii") or hasattr(obj, "BendRadius")
    if not target or target[0] is None:
        if was_bent:
            raise ValueError(f"{obj.Label}: the path of this bent piece is gone")
        return [], False
    source, names = target
    if was_bent and not any(names):
        raise ValueError(f"{obj.Label}: its Target names no edge of {source.Label} to follow")
    gone = "{}: {} has no straight edge or circular arc {} any more"
    if len(names) < 2:
        edge = target_edge(obj)
        if not is_circular_arc(edge):
            if was_bent and not is_profile_path(edge):
                raise ValueError(gone.format(obj.Label, source.Label, *names))
            return [], False
        _check_attached(obj)
        return [edge_run(edge, obj.MapReversed)], False
    edges = []
    for name in names:
        try:
            edge = source.getSubObject(name)
        except Exception:
            edge = None
        if not is_profile_path(edge):
            raise ValueError(gone.format(obj.Label, source.Label, name))
        edges.append((name, edge))
    middle = obj.MapPathParameter == 0.5
    try:
        runs, closed = chain_runs(edges, obj.MapReversed, middle)
    except ValueError as error:
        cause = " (MapPathParameter 0.5)" if middle else ""
        raise ValueError(f"{obj.Label}: the path of this bent piece is broken: {error}{cause}") from None
    # The profile_chain.Piece it was made from: at an end of its first edge, or in the middle of it.
    _check_attached(obj, middle=True)
    if getattr(obj, "ClosedPath", False) and not closed:
        raise ValueError(f"{obj.Label}: the path of this bent piece is broken: it was closed and is open now")
    return runs, closed


def _check_attached(obj, middle=False):
    """ValueError when ``obj`` is not attached at end A of its path: at an end of its first edge, or in the ``middle``."""
    end = 0 if obj.MapReversed else 1
    if obj.MapPathParameter != end and not (middle and obj.MapPathParameter == 0.5):
        raise ValueError(
            f"{obj.Label}: its section is away from end A of its path: with MapReversed "
            f"{'on' if obj.MapReversed else 'off'} its MapPathParameter must be {end}, not {obj.MapPathParameter:g}"
        )
    along = obj.AttachmentOffset.Base.z
    if obj.MapMode != "Deactivated" and abs(along) > EDGE_EPSILON:
        raise ValueError(
            f"{obj.Label}: its AttachmentOffset moves it {along:g} mm along its path, away from end A: set the Z of its "
            "position to 0, and use OffsetA and OffsetB to lengthen or shorten the bent piece"
        )


def _upward(obj, axis):
    """``axis`` or its opposite: the one that looks up in the source of the path of ``obj`` (``above``), so that a section
    keeps its side of a sketch wherever the sketch is. A sketch has its normal up."""
    frame = obj.Target[0].getSubObject(obj.Target[1][0], 3).Rotation
    return frame.multVec(above(frame.inverted().multVec(axis)))


def _welded_up(obj):
    """Where the section of ``obj`` looks up as a piece to weld into the bent path of its BendEdge, or None: it is none,
    or its edge is not joined tangent to a bend of that path any more."""
    path, target = getattr(obj, "BendEdge", None), obj.Target
    if not path or path[0] != target[0] or target[1][0] not in path[1]:
        return None

    def edge_of(name):
        try:
            return path[0].getSubObject(name)
        except Exception:
            return None

    edges = [(name, edge_of(name)) for name in path[1]]
    return carried_up(edges, target[1][0], obj.MapReversed, lambda axis: _upward(obj, axis))


def _leave_path(obj, roll):
    """``obj`` is not joined to a bend of the path it was made for (BendEdge): it is a profile on its own, turned by
    ``roll``. It keeps the path while its edge is one of it, to match it once joined again."""
    path = getattr(obj, "BendEdge", None)
    if not path:
        return
    left = path[0] != obj.Target[0] or obj.Target[1][0] not in path[1]
    if left:
        obj.removeProperty("BendEdge")
    if left or roll != getattr(obj, "BendRoll", 0.0):
        App.Console.PrintWarning(
            f"{obj.Label}: its edge is not joined to the bends it was made to match: its section is that of a profile on "
            "its own.\n"
        )


def bending_roll(obj, up):
    """(roll, placement): how much the section of the profile ``obj`` turns about its path to look ``up`` (degrees), and
    the placement it has then.

    FreeCAD attaches a profile upright, which rolls its section against the plane of a tilted sketch. The frame its
    offsets and its rotation start from is turned until its Y looks along ``up``: on the bending plane (L21), or as the
    bent piece it is welded into has it there (L33). It does so already in a level sketch: no roll. An AttachmentOffset
    with expressions of the user stays as it is, with a warning when it turns the section otherwise.
    """
    before = getattr(obj, "BendRoll", 0.0)
    if obj.MapMode == "Deactivated":
        return before, obj.Placement
    frame = obj.Placement.multiply(obj.AttachmentOffset.inverse())
    ahead, now = (frame.Rotation.multVec(unit) for unit in (vec(0, 0, 1), vec(0, 1, 0)))
    roll = math.degrees(math.atan2(now.cross(up).dot(ahead), now.dot(up)))
    # The roll it has already, or none, but for the rounding.
    roll = next((same for same in (0.0, before) if abs(roll - same) < ROLL_EPSILON), roll)
    if not _drives_attachment(obj):
        if not obj.AttachmentOffset.Rotation.isSame(_turned_offset(obj, roll).Rotation, 1e-7):
            App.Console.PrintWarning(
                f"{obj.Label}: its AttachmentOffset does not follow RotationAngle, OffsetX and OffsetY: it is left as it "
                "is, and the section is not turned to the plane of the bend.\n"
            )
        return before, obj.Placement
    if _is_turned(obj, roll):
        return roll, obj.Placement
    return roll, frame.multiply(_turned_offset(obj, roll))


def _turned(angle):
    return App.Placement(vec(), App.Rotation(vec(0, 0, 1), angle))


def _turned_offset(obj, roll):
    """The AttachmentOffset the rotation and the offsets of ``obj`` give, turned by ``roll`` degrees."""
    base = obj.AttachmentOffset.Base
    if hasattr(obj, "OffsetX"):
        base = vec(obj.OffsetX.Value, obj.OffsetY.Value, base.z)
    else:
        base = _turned(-getattr(obj, "BendRoll", 0.0)).multVec(base)
    # About +Z also past 180 degrees: the expression of its angle turns about the axis the rotation has.
    return App.Placement(_turned(roll).multVec(base), App.Rotation(vec(0, 0, 1), obj.RotationAngle + roll))


def _attachment_expressions(obj, roll):
    """{path: expression} that drive the AttachmentOffset of ``obj``: longer ones when it has a ``roll``."""
    turn = "BendRoll * 1 deg"
    angle, x, y = (
        (
            "RotationAngle + BendRoll",
            f"OffsetX * cos({turn}) - OffsetY * sin({turn})",
            f"OffsetX * sin({turn}) + OffsetY * cos({turn})",
        )
        if roll
        else ("RotationAngle", "OffsetX", "OffsetY")
    )
    expressions = {".AttachmentOffset.Rotation.Angle": angle}
    if hasattr(obj, "OffsetX"):  # Profiles saved before the offsets have none.
        expressions.update({".AttachmentOffset.Base.x": x, ".AttachmentOffset.Base.y": y})
    return expressions


def _drives_attachment(obj):
    """Whether every expression of the AttachmentOffset of ``obj`` is one of _attachment_expressions, not the user's.
    One that moves it along its path does not turn it."""
    current = dict(obj.ExpressionEngine)
    plain, longer = (_attachment_expressions(obj, roll) for roll in (False, True))
    others = {path for path in current if path.lstrip(".").startswith("AttachmentOffset")} - {*plain}
    return others <= {".AttachmentOffset.Base.z"} and all(
        current.get(path) in (plain[path], longer[path]) for path in plain
    )


def _is_turned(obj, roll):
    """Whether ``obj`` has its attachment turned by ``roll`` degrees, with the expressions that keep it."""
    wanted = _attachment_expressions(obj, roll).items()
    return roll == getattr(obj, "BendRoll", 0.0) and wanted <= dict(obj.ExpressionEngine).items()


def _set_roll(obj, roll):
    """Turn the attachment of ``obj`` by ``roll`` degrees (bending_roll), its expressions included, unless the user
    drives it. A profile without roll has neither the property nor the longer expressions."""
    if _is_turned(obj, roll) or not _drives_attachment(obj):
        return
    obj.AttachmentOffset = _turned_offset(obj, roll)
    if roll:
        if not hasattr(obj, "BendRoll"):
            obj.addProperty(
                "App::PropertyFloat", "BendRoll", "Bend", "Turn of the section to its bending plane (degrees)"
            )
            obj.setEditorMode("BendRoll", 1)
        obj.BendRoll = roll
    for path, expression in _attachment_expressions(obj, roll).items():
        obj.setExpression(path, expression)
    if not roll and hasattr(obj, "BendRoll"):
        obj.removeProperty("BendRoll")


# Read-only properties of a bent profile only: the cut list reads its bend (S4). The first two are those of a profile on
# one arc; one over a chain of edges has the lists instead, one value per bend from end A to end B.
BEND_PROPERTIES = (
    ("BendRadius", "App::PropertyLength", "Bend radius on the axis through the section centroid"),
    ("BendAngle", "App::PropertyAngle", "Bend angle, OffsetA and OffsetB included"),
    (
        "BendRadii",
        "App::PropertyFloatList",
        "Radius (mm) of each bend from end A to end B, on the axis through the section centroid",
    ),
    (
        "BendAngles",
        "App::PropertyFloatList",
        "Angle (degrees) of each bend from end A to end B, OffsetA and OffsetB included in a bend at that end",
    ),
)


def _set_bend(obj, values):
    """Give ``obj`` the bend properties ``values`` ({name: value}) and take away the other ones."""
    for name, kind, doc in BEND_PROPERTIES:
        if name not in values:
            if name in obj.PropertiesList:
                obj.removeProperty(name)
            continue
        if name not in obj.PropertiesList:
            obj.addProperty(kind, name, "Bend", doc)
            obj.setEditorMode(name, 1)
        setattr(obj, name, values[name])


def _add_bend_k_factor(obj, k_factor=NOMINAL_K):
    """Give ``obj`` its BendKFactor. A straight profile has it too: it is kept while its path is not bent."""
    obj.addProperty(
        "App::PropertyFloat",
        "BendKFactor",
        "Bend",
        "K-factor of the bends, for the length to cut only: each one is cut angle x (K-factor - 0.5) x depth of the "
        "section longer than it is drawn. 0.5: as drawn",
    ).BendKFactor = k_factor


def bevel_turns(obj):
    """The turns ((axis, degrees), ...), one after the other, that take the square cut of end A of the profile ``obj``,
    and that of end B, to its bevels: about the point of its path there, in the frame of its section.

    Within the 60 degrees ``execute`` keeps them in: an expression leaves its property past them."""
    x, y, z = vec(1, 0, 0), vec(0, 1, 0), vec(0, 0, 1)

    def bevel(name):
        return max(-60, min(60, getattr(obj, f"Bevel{name}")))

    if hasattr(obj, "BevelStartCut"):
        start = (y, bevel("StartCut")), (z, -bevel("StartRotate"))
        return start, ((y, -bevel("EndCut")), (z, -bevel("EndRotate")))
    return ((y, bevel("ACutY")), (x, -bevel("ACutX"))), ((y, -bevel("BCutY")), (x, bevel("BCutX")))


def cut_normals(obj):
    """Outward unit normals of the cuts of ends A and B of the profile ``obj``, each in the frame of its section there:
    those of the straight bar, also for a profile that is bent afterwards."""
    normals = []
    for normal, turns in zip((vec(0, 0, -1), vec(0, 0, 1)), bevel_turns(obj)):
        for axis, degrees in turns:
            normal = App.Rotation(axis, degrees).multVec(normal)
        normals.append(normal)
    return normals


def cut_slope(normal):
    """Mm an end goes further per mm across its section (x + iy), cut with the outward ``normal``, in its frame."""
    return complex(-normal.x, -normal.y) / abs(normal.z)


def _reach_across(section, slope):
    """How far (mm) a cut of ``slope`` (cut_slope) goes into the piece at the edge of ``section``, from its path."""
    turned = section.copy()
    turned.rotate(vec(), vec(0, 0, 1), -math.degrees(cmath.phase(-slope)))
    return turned.optimalBoundingBox(False).XMax * abs(slope)


def _bar_maker(section, turns, size, corner, miters=None):
    """bar(low, high, *ends): ``section`` along a straight bar, Z ``low`` to ``high``, with the cuts of ``ends`` (0: A,
    1: B): the bevels ``turns`` (as _bevel_box takes them, with ``size`` and ``corner``), and the ``miters``.

    These are {end: ([(slope, past)], extended)}: planes past the end by ``past`` mm on the path and by ``slope``
    (cut_slope) across the section. ``extended``: the bar goes on to them, and its bevel there is not cut.
    """
    miters, box = miters or {}, section.BoundBox
    radius = math.hypot(max(abs(box.XMin), abs(box.XMax)), max(abs(box.YMin), abs(box.YMax)))

    def bar(low, high, *ends):
        at, more = (low, high), [0, 0]
        for end in ends:
            planes, extended = miters.get(end, ((), False))
            far = [past + abs(slope) * radius for slope, past in planes] if extended else []
            more[end] = size / 4 + max([0, *far])
        solid = section.copy()
        solid.translate(vec(0, 0, low - more[0]))
        whole = solid = solid.extrude(vec(0, 0, high - low + sum(more)))
        for end in ends:
            planes, extended = miters.get(end, ((), False))
            if not extended:
                solid = solid.cut(_bevel_box(turns[end], end, at[end], size, corner))
            way = 1 if end else -1
            for slope, past in planes:
                if not solid.Solids:  # All of it is cut off already: a null shape cannot be cut.
                    return solid
                kept = vec(slope.real, slope.imag, -way).normalize()
                plane = MiterPlane(vec(0, 0, at[end] + way * past), kept, None, None)
                solid = solid.cut(plane.removal_volume(whole))
        return solid

    return bar


def _sides_at(wire, swept, faces):
    """Those of ``faces``, the sides of a beveled end, that start at the ``wire`` of its joint with the bend, in the order
    of the ``swept`` ones of a square end."""
    middles = [edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2) for edge in wire.Edges]
    found = []
    for side in swept:
        for middle in map(Part.Vertex, middles):
            if side.distToShape(middle)[0] <= SIDE_TOLERANCE:
                found += [face for face in faces if face.distToShape(middle)[0] <= SIDE_TOLERANCE][:1]
    return found


def _by_order(solid):
    """``solid`` with its faces and edges named by their order only, as those of a straight profile.

    FreeCAD gives the repeated faces of a bent piece other names at every recompute: it lost what is attached to one once
    the path changed, or linked it to another, and a hole was then measured from the wrong corner.
    """
    solid = solid.copy()
    solid.ElementMap = {}
    return solid


def _bevel_box(turns, end, at, size, corner):
    """The box of ``size`` that cuts off all there is past the end ``end`` (0: A, 1: B) of a bar along Z, ``at`` its Z,
    beveled by ``turns`` (bevel_turns); ``corner``: where the anchor puts the section."""
    box = Part.makeBox(size, size, size)
    box.translate(vec(-size / 2 + corner.x, -size / 2 + corner.y, at if end else at - size))
    for axis, degrees in turns:
        box.rotate(vec(0, 0, at), axis, degrees)
    return box


class Profile:
    def __init__(
        self,
        obj,
        init_w,
        init_h,
        init_mt,
        init_ft,
        init_r1,
        init_r2,
        init_len,
        init_wg,
        init_unit_price,
        init_mf,
        init_anchor_x,
        init_anchor_y,
        material,
        fam,
        size_name,
        bevels_combined,
        link_sub=None,
        custom_profile=None,
        init_mirror_h=False,
        init_mirror_v=False,
        init_rotation=0.0,
        init_offset_a=0.0,
        init_offset_b=0.0,
        catalog_family=None,
        init_lip_length=0.0,
        init_offset_x=0.0,
        init_offset_y=0.0,
        init_bend_k_factor=NOMINAL_K,
    ):
        """
        Constructor. Add properties to FreeCAD Profile object. Profile object have 11 nominal properties associated
        with initialization value 'init_w' to 'init_anchor_y' : ProfileHeight, ProfileWidth, [...] AnchorY (0,1,2). Depending
        on 'bevels_combined' parameters, there is 4 others properties for bevels : BevelACutY, etc. Depending on
        'fam' parameter, there is properties specific to profile family.
        """

        self.Type = "Profile"

        obj.addProperty(
            "App::PropertyString",
            "PID",
            "Profile",
            "Profile ID",
        ).PID = ""

        obj.addProperty(
            "App::PropertyString",
            "MaxProFrameVersion",
            "Profile",
            "MaxProFrame version used to create the object",
        ).MaxProFrameVersion = ff_version

        obj.addProperty(
            "App::PropertyString",
            "Material",
            "Profile",
            "",
        ).Material = material
        obj.addProperty(
            "App::PropertyString",
            "Family",
            "Profile",
            "",
        ).Family = fam

        obj.addProperty(
            "App::PropertyString",
            "CatalogFamily",
            "Profile",
            "Catalog family variant name",
        ).CatalogFamily = (
            catalog_family if catalog_family is not None else fam
        )

        # Library sections live outside the profile's Part; the section stays editable.
        add_custom_profile_link(obj, read_only=False)

        obj.addProperty(
            "App::PropertyString",
            "SizeName",
            "Profile",
            "",
        ).SizeName = size_name

        obj.addProperty(
            "App::PropertyFloat",
            "ProfileHeight",
            "Profile",
            "",
        ).ProfileHeight = init_h
        obj.addProperty("App::PropertyFloat", "ProfileWidth", "Profile", "").ProfileWidth = init_w
        obj.addProperty("App::PropertyFloat", "ProfileLength", "Profile", "").ProfileLength = init_len  # should it be ?

        obj.addProperty(
            "App::PropertyFloat", "Thickness", "Profile", "Thickness of all the profile or the web"
        ).Thickness = init_mt
        obj.addProperty(
            "App::PropertyFloat", "ThicknessFlange", "Profile", "Thickness of the flanges"
        ).ThicknessFlange = init_ft

        obj.addProperty("App::PropertyFloat", "RadiusLarge", "Profile", "Large radius").RadiusLarge = init_r1
        obj.addProperty("App::PropertyFloat", "RadiusSmall", "Profile", "Small radius").RadiusSmall = init_r2
        obj.addProperty(
            "App::PropertyBool", "MakeFillet", "Profile", "Whether to draw the fillets or not"
        ).MakeFillet = init_mf

        if fam == "C":
            obj.addProperty("App::PropertyFloat", "LipLength", "Profile", "Lip length for C profiles").LipLength = (
                float(init_lip_length)
            )

        if not bevels_combined:
            obj.addProperty(
                "App::PropertyFloat", "BevelACutY", "Profile", "Bevel on First axle at the start of the profile"
            ).BevelACutY = 0
            obj.addProperty(
                "App::PropertyFloat",
                "BevelACutX",
                "Profile",
                "Rotate the cut on Second axle at the start of the profile",
            ).BevelACutX = 0
            obj.addProperty(
                "App::PropertyFloat", "BevelBCutY", "Profile", "Bevel on First axle at the end of the profile"
            ).BevelBCutY = 0
            obj.addProperty(
                "App::PropertyFloat",
                "BevelBCutX",
                "Profile",
                "Rotate the cut on Second axle at the end of the profile",
            ).BevelBCutX = 0
        if bevels_combined:
            # TODO NOT USED
            obj.addProperty(
                "App::PropertyFloat", "BevelStartCut", "Profile", "Bevel at the start of the profile"
            ).BevelStartCut = 0
            obj.addProperty(
                "App::PropertyFloat", "BevelStartRotate", "Profile", "Rotate the second cut on Profile axle"
            ).BevelStartRotate = 0
            obj.addProperty(
                "App::PropertyFloat", "BevelEndCut", "Profile", "Bevel on First axle at the end of the profile"
            ).BevelEndCut = 0
            obj.addProperty(
                "App::PropertyFloat", "BevelEndRotate", "Profile", "Rotate the second cut on Profile axle"
            ).BevelEndRotate = 0

        obj.addProperty("App::PropertyFloat", "OffsetA", "Profile", "Parameter for structure").OffsetA = init_offset_a

        obj.addProperty("App::PropertyFloat", "OffsetB", "Profile", "Parameter for structure").OffsetB = init_offset_b

        obj.addProperty("App::PropertyFloat", "LinearWeight", "Base", "Linear weight in kg/m").LinearWeight = init_wg
        obj.addProperty("App::PropertyFloat", "ApproxWeight", "Base", "Approximate weight in Kilogram").ApproxWeight = (
            obj.LinearWeight * init_len / 1000
        )
        obj.setEditorMode("ApproxWeight", 1)  # user doesn't change !

        obj.addProperty("App::PropertyFloat", "UnitPrice", "Base", "Approximate linear price").UnitPrice = (
            init_unit_price
        )
        obj.addProperty("App::PropertyFloat", "Price", "Base", "Profile Price").Price = (
            init_unit_price * init_len / 1000
        )
        obj.setEditorMode("Price", 1)  # user doesn't change !

        obj.addProperty("App::PropertyEnumeration", "AnchorX", "Profile", "Path alignment (horizontal)").AnchorX = (
            ANCHOR_X
        )
        obj.AnchorX = ANCHOR_X[normalize_anchor(init_anchor_x)]
        obj.addProperty("App::PropertyEnumeration", "AnchorY", "Profile", "Path alignment (vertical)").AnchorY = (
            ANCHOR_Y
        )
        obj.AnchorY = ANCHOR_Y[normalize_anchor(init_anchor_y)]
        if hasattr(obj, "CenteredOnWidth") or hasattr(obj, "CenteredOnHeight"):
            obj.AnchorX = "Center" if getattr(obj, "CenteredOnWidth", False) else "Left"
            obj.AnchorY = "Center" if getattr(obj, "CenteredOnHeight", False) else "Bottom"

        obj.addProperty(
            "App::PropertyBool", "MirrorH", "Profile", "Mirror cross-section horizontally (flip X)"
        ).MirrorH = bool(init_mirror_h)
        obj.addProperty(
            "App::PropertyBool", "MirrorV", "Profile", "Mirror cross-section vertically (flip Y)"
        ).MirrorV = bool(init_mirror_v)

        obj.addProperty(
            "App::PropertyFloat", "RotationAngle", "Profile", "Rotation of cross-section around path axis (degrees)"
        ).RotationAngle = float(init_rotation)
        # Apply rotation via AttachmentOffset (Angle in degrees)
        obj.setExpression(".AttachmentOffset.Rotation.Angle", "RotationAngle")

        # Edge offsets drive AttachmentOffset.Base, which a Placement applies after its rotation:
        # the displacement stays in the edge frame (X in the sketch plane, Y along its normal)
        # whatever the section rotation or mirrors.
        obj.addProperty(
            "App::PropertyDistance", "OffsetX", "Profile", "Displacement from the path edge, in the sketch plane"
        ).OffsetX = float(init_offset_x)
        obj.addProperty(
            "App::PropertyDistance", "OffsetY", "Profile", "Displacement from the path edge, along the sketch normal"
        ).OffsetY = float(init_offset_y)
        obj.setExpression(".AttachmentOffset.Base.x", "OffsetX")
        obj.setExpression(".AttachmentOffset.Base.y", "OffsetY")

        _add_bend_k_factor(obj, float(init_bend_k_factor))

        if link_sub:
            # A profile may stay at document root while its sketch belongs to a Body.
            obj.addProperty("App::PropertyLinkSubGlobal", "Target", "Base", "Target face").Target = link_sub

        if custom_profile:
            obj.CustomProfile = custom_profile
            obj.Family = "Custom Profile"
            if hasattr(obj, "CatalogFamily"):
                obj.CatalogFamily = "Custom Profile"

            obj.ProfileWidth = custom_profile.Shape.BoundBox.XLength
            obj.ProfileHeight = custom_profile.Shape.BoundBox.YLength

        # structure
        obj.addProperty("App::PropertyLength", "Width", "Structure", "Parameter for structure").Width = obj.ProfileWidth
        obj.addProperty("App::PropertyLength", "Height", "Structure", "Parameter for structure").Height = (
            obj.ProfileHeight
        )
        obj.addProperty(
            "App::PropertyLength",
            "Length",
            "Structure",
            "Parameter for structure",
        ).Length = obj.ProfileLength
        obj.addProperty("App::PropertyBool", "Cutout", "Structure", "Has Cutout").Cutout = False

        obj.setEditorMode("Width", 1)  # user doesn't change !
        obj.setEditorMode("Height", 1)
        obj.setEditorMode("Length", 1)
        obj.setEditorMode("Cutout", 1)

        obj.addProperty(
            "App::PropertyString",
            "CuttingAngleA",
            "Structure",
            "Cutting Angle A",
        )
        obj.setEditorMode("CuttingAngleA", 1)
        obj.addProperty(
            "App::PropertyString",
            "CuttingAngleB",
            "Structure",
            "Cutting Angle B",
        )
        obj.setEditorMode("CuttingAngleB", 1)

        self.bevels_combined = bevels_combined
        obj.Proxy = self

    def set_properties(
        self,
        obj,
        init_w,
        init_h,
        init_mt,
        init_ft,
        init_r1,
        init_r2,
        init_len,
        init_wg,
        init_unit_price,
        init_mf,
        init_anchor_x,
        init_anchor_y,
        material,
        fam,
        size_name,
        init_mirror_h=False,
        init_mirror_v=False,
        init_rotation=0.0,
        catalog_family=None,
        init_lip_length=None,
        init_offset_x=None,
        init_offset_y=None,
    ):
        self.run_compatibility_migrations(obj)

        obj.Material = material
        obj.Family = fam
        obj.SizeName = size_name

        catalog_fam = catalog_family if catalog_family is not None else fam
        if not hasattr(obj, "CatalogFamily"):
            obj.addProperty(
                "App::PropertyString",
                "CatalogFamily",
                "Profile",
                "Catalog family variant name",
            )
        obj.CatalogFamily = catalog_fam

        def assign(prop, value):
            # An expression drives the property on its own: a typed value never goes over it.
            if expression_of(obj, prop) is None:
                setattr(obj, prop, value)

        assign("ProfileHeight", init_h)
        assign("ProfileWidth", init_w)
        assign("ProfileLength", init_len)  # should it be ?

        assign("Thickness", init_mt)
        assign("ThicknessFlange", init_ft)

        assign("RadiusLarge", init_r1)
        assign("RadiusSmall", init_r2)
        obj.MakeFillet = init_mf

        if fam == "C":
            if not hasattr(obj, "LipLength"):
                obj.addProperty("App::PropertyFloat", "LipLength", "Profile", "Lip length for C profiles").LipLength = (
                    0.0
                )
            if init_lip_length is not None:
                assign("LipLength", float(init_lip_length))

        # if not bevels_combined:
        #     obj.BevelACutY", "Profile",
        #                     "Bevel on First axle at the start of the profile").BevelACutY = 0
        #     obj.BevelACutX", "Profile",
        #                     "Rotate the cut on Second axle at the start of the profile").BevelACutX = 0
        #     obj.BevelBCutY", "Profile",
        #                     "Bevel on First axle at the end of the profile").BevelBCutY = 0
        #     obj.BevelBCutX", "Profile",
        #                     "Rotate the cut on Second axle at the end of the profile").BevelBCutX = 0
        # if bevels_combined:
        #     obj.BevelStartCut", "Profile",
        #                     "Bevel at the start of the profile").BevelStartCut = 0
        #     obj.BevelStartRotate", "Profile",
        #                     "Rotate the second cut on Profile axle").BevelStartRotate = 0
        #     obj.BevelEndCut", "Profile",
        #                     "Bevel on First axle at the end of the profile").BevelEndCut = 0
        #     obj.BevelEndRotate", "Profile",
        #                     "Rotate the second cut on Profile axle").BevelEndRotate = 0

        assign("LinearWeight", init_wg)
        assign("UnitPrice", init_unit_price)

        obj.AnchorX = ANCHOR_X[normalize_anchor(init_anchor_x)]
        obj.AnchorY = ANCHOR_Y[normalize_anchor(init_anchor_y)]
        obj.MirrorH = bool(init_mirror_h)
        obj.MirrorV = bool(init_mirror_v)
        assign("RotationAngle", float(init_rotation))
        if init_offset_x is not None:
            assign("OffsetX", float(init_offset_x))
        if init_offset_y is not None:
            assign("OffsetY", float(init_offset_y))

        # obj.OffsetA = .0  # Property for structure
        # obj.OffsetB = .0  # Property for structure

    def on_changed(self, obj, p):
        if getattr(obj, "Family", None) == "C" and p in ("LipLength", "RadiusLarge", "MakeFillet"):
            self.execute(obj)
            return

        if (
            p == "ProfileWidth"
            or p == "ProfileHeight"
            or p == "Thickness"
            or p == "FilletRadius"
            or p == "Centered"
            or p == "Length"
            or p == "BevelACutY"
            or p == "BevelBCutY"
            or p == "BevelACutX"
            or p == "BevelBCutX"
            or p == "BevelStartCut"
            or p == "BevelEndCut"
            or p == "BevelStartRotate"
            or p == "BevelEndRotate"
            or p == "OffsetA"
            or p == "OffsetB"
            or p == "AnchorX"
            or p == "AnchorY"
            or p == "MirrorH"
            or p == "MirrorV"
            or p == "RotationAngle"
        ):
            self.execute(obj)

    def execute(self, obj, *, _section_only=False):
        self.run_compatibility_migrations(obj)
        self._validate_angle_fillets(obj)
        custom_section_face = None
        if getattr(obj, "Family", None) == "Custom Profile":
            custom_section_face = self._validate_and_build_custom_section(obj)

        runs, closed = bent_path(obj)
        bent = bool(runs)
        if not bent:  # A bent profile gets its length from its section (_bent_shape).
            edge = target_edge(obj)
            try:
                L = edge.Length
                L += obj.OffsetA + obj.OffsetB
                obj.ProfileLength = L
            except Exception:
                L = obj.ProfileLength + obj.OffsetA + obj.OffsetB

            obj.ApproxWeight = obj.LinearWeight * L / 1000
            obj.Price = obj.UnitPrice * L / 1000

        W = obj.ProfileWidth
        H = obj.ProfileHeight
        if custom_section_face is not None:
            W = custom_section_face.BoundBox.XLength
            H = custom_section_face.BoundBox.YLength
        # Circular catalogs specify diameter as Height and may omit Width entirely.
        # Use that actual section extent for horizontal anchors and mirror centers,
        # without rewriting the stored (possibly legacy) ProfileWidth property.
        if obj.Family in ("Round Bar", "Pipe"):
            W = H
        pl = obj.Placement
        TW = obj.Thickness
        TF = obj.ThicknessFlange

        R = obj.RadiusLarge
        r = obj.RadiusSmall
        d = vec(0, 0, 1)

        w = h = 0

        if self.bevels_combined == False:
            if obj.BevelACutY > 60:
                obj.BevelACutY = 60
            if obj.BevelACutY < -60:
                obj.BevelACutY = -60
            if obj.BevelACutX > 60:
                obj.BevelACutX = 60
            if obj.BevelACutX < -60:
                obj.BevelACutX = -60

            if obj.BevelBCutY > 60:
                obj.BevelBCutY = 60
            if obj.BevelBCutY < -60:
                obj.BevelBCutY = -60
            if obj.BevelBCutX > 60:
                obj.BevelBCutX = 60
            if obj.BevelBCutX < -60:
                obj.BevelBCutX = -60

        if self.bevels_combined == True:
            if obj.BevelStartCut > 60:
                obj.BevelStartCut = 60
            if obj.BevelStartCut < -60:
                obj.BevelStartCut = -60
            if obj.BevelStartRotate > 60:
                obj.BevelStartRotate = 60
            if obj.BevelStartRotate < -60:
                obj.BevelStartRotate = -60

            if obj.BevelEndCut > 60:
                obj.BevelEndCut = 60
            if obj.BevelEndCut < -60:
                obj.BevelEndCut = -60
            if obj.BevelEndRotate > 60:
                obj.BevelEndRotate = 60
            if obj.BevelEndRotate < -60:
                obj.BevelEndRotate = -60

        w, h = anchor_shift(obj.AnchorX, obj.AnchorY, W, H)

        if obj.Family == "Equal Leg Angles" or obj.Family == "Unequal Leg Angles":
            if obj.MakeFillet == False:
                p1 = vec(0 + w, 0 + h, 0)
                p2 = vec(0 + w, H + h, 0)
                p3 = vec(TW + w, H + h, 0)
                p4 = vec(TW + w, TW + h, 0)
                p5 = vec(W + w, TW + h, 0)
                p6 = vec(W + w, 0 + h, 0)

                L1 = Part.makeLine(p1, p2)
                L2 = Part.makeLine(p2, p3)
                L3 = Part.makeLine(p3, p4)
                L4 = Part.makeLine(p4, p5)
                L5 = Part.makeLine(p5, p6)
                L6 = Part.makeLine(p6, p1)

                wire1 = Part.Wire([L1, L2, L3, L4, L5, L6])

            if obj.MakeFillet == True:
                p1 = vec(0 + w, 0 + h, 0)
                p2 = vec(0 + w, H + h, 0)
                p3 = vec(TW - r + w, H + h, 0)
                p4 = vec(TW + w, H - r + h, 0)
                p5 = vec(TW + w, TW + R + h, 0)
                p6 = vec(TW + R + w, TW + h, 0)
                p7 = vec(W - r + w, TW + h, 0)
                p8 = vec(W + w, TW - r + h, 0)
                p9 = vec(W + w, 0 + h, 0)
                c1 = vec(TW - r + w, H - r + h, 0)
                c2 = vec(TW + R + w, TW + R + h, 0)
                c3 = vec(W - r + w, TW - r + h, 0)

                L1 = _line_if_distinct(p1, p2)
                L2 = _line_if_distinct(p2, p3)
                L3 = _line_if_distinct(p4, p5)
                L4 = _line_if_distinct(p6, p7)
                L5 = _line_if_distinct(p8, p9)
                L6 = _line_if_distinct(p9, p1)
                A1 = Part.makeCircle(r, c1, d, 0, 90)
                A2 = Part.makeCircle(R, c2, d, 180, 270)
                A3 = Part.makeCircle(r, c3, d, 0, 90)

                wire1 = Part.Wire(_compact_edges(L1, L2, A1, L3, A2, L4, A3, L5, L6))

            p = Part.Face(wire1)

        if (
            obj.Family == "Flat Sections"
            or obj.Family == "Square"
            or obj.Family == "Square Hollow"
            or obj.Family == "Rectangular Hollow"
        ):
            wire1 = wire2 = 0

            if obj.Family == "Square" or obj.Family == "Flat Sections":
                p1 = vec(0 + w, 0 + h, 0)
                p2 = vec(0 + w, H + h, 0)
                p3 = vec(W + w, H + h, 0)
                p4 = vec(W + w, 0 + h, 0)
                L1 = Part.makeLine(p1, p2)
                L2 = Part.makeLine(p2, p3)
                L3 = Part.makeLine(p3, p4)
                L4 = Part.makeLine(p4, p1)
                wire1 = Part.Wire([L1, L2, L3, L4])

            if obj.MakeFillet == False and (obj.Family == "Square Hollow" or obj.Family == "Rectangular Hollow"):
                p1 = vec(0 + w, 0 + h, 0)
                p2 = vec(0 + w, H + h, 0)
                p3 = vec(W + w, H + h, 0)
                p4 = vec(W + w, 0 + h, 0)
                p5 = vec(TW + w, TW + h, 0)
                p6 = vec(TW + w, H + h - TW, 0)
                p7 = vec(W + w - TW, H + h - TW, 0)
                p8 = vec(W + w - TW, TW + h, 0)

                L1 = Part.makeLine(p1, p2)
                L2 = Part.makeLine(p2, p3)
                L3 = Part.makeLine(p3, p4)
                L4 = Part.makeLine(p4, p1)
                L5 = Part.makeLine(p5, p6)
                L6 = Part.makeLine(p6, p7)
                L7 = Part.makeLine(p7, p8)
                L8 = Part.makeLine(p8, p5)

                wire1 = Part.Wire([L1, L2, L3, L4])
                wire2 = Part.Wire([L5, L6, L7, L8])

            if obj.MakeFillet == True and (obj.Family == "Square Hollow" or obj.Family == "Rectangular Hollow"):
                p1 = vec(0 + w, 0 + R + h, 0)
                p2 = vec(0 + w, H - R + h, 0)
                p3 = vec(R + w, H + h, 0)
                p4 = vec(W - R + w, H + h, 0)
                p5 = vec(W + w, H - R + h, 0)
                p6 = vec(W + w, R + h, 0)
                p7 = vec(W - R + w, 0 + h, 0)
                p8 = vec(R + w, 0 + h, 0)

                c1 = vec(R + w, R + h, 0)
                c2 = vec(R + w, H - R + h, 0)
                c3 = vec(W - R + w, H - R + h, 0)
                c4 = vec(W - R + w, R + h, 0)

                L1 = _line_if_distinct(p1, p2)
                L2 = _line_if_distinct(p3, p4)
                L3 = _line_if_distinct(p5, p6)
                L4 = _line_if_distinct(p7, p8)
                A1 = Part.makeCircle(R, c1, d, 180, 270)
                A2 = Part.makeCircle(R, c2, d, 90, 180)
                A3 = Part.makeCircle(R, c3, d, 0, 90)
                A4 = Part.makeCircle(R, c4, d, 270, 0)

                wire1 = Part.Wire(_compact_edges(L1, A2, L2, A3, L3, A4, L4, A1))

                p1 = vec(TW + w, TW + r + h, 0)
                p2 = vec(TW + w, H - TW - r + h, 0)
                p3 = vec(TW + r + w, H - TW + h, 0)
                p4 = vec(W - TW - r + w, H - TW + h, 0)
                p5 = vec(W - TW + w, H - TW - r + h, 0)
                p6 = vec(W - TW + w, TW + r + h, 0)
                p7 = vec(W - TW - r + w, TW + h, 0)
                p8 = vec(TW + r + w, TW + h, 0)

                c1 = vec(TW + r + w, TW + r + h, 0)
                c2 = vec(TW + r + w, H - TW - r + h, 0)
                c3 = vec(W - TW - r + w, H - TW - r + h, 0)
                c4 = vec(W - TW - r + w, TW + r + h, 0)

                L1 = _line_if_distinct(p1, p2)
                L2 = _line_if_distinct(p3, p4)
                L3 = _line_if_distinct(p5, p6)
                L4 = _line_if_distinct(p7, p8)
                A1 = Part.makeCircle(r, c1, d, 180, 270)
                A2 = Part.makeCircle(r, c2, d, 90, 180)
                A3 = Part.makeCircle(r, c3, d, 0, 90)
                A4 = Part.makeCircle(r, c4, d, 270, 0)

                wire2 = Part.Wire(_compact_edges(L1, A2, L2, A3, L3, A4, L4, A1))

            if wire2:
                p1 = Part.Face(wire1)
                p2 = Part.Face(wire2)
                p = p1.cut(p2)
            else:
                p = Part.Face(wire1)

        if obj.Family == "Channels":
            # A straight web and two parallel flanges, open toward positive X.
            points = [
                vec(w, h, 0),
                vec(w, H + h, 0),
                vec(W + w, H + h, 0),
                vec(W + w, H - TF + h, 0),
                vec(TW + w, H - TF + h, 0),
                vec(TW + w, TF + h, 0),
                vec(W + w, TF + h, 0),
                vec(W + w, h, 0),
                vec(w, h, 0),
            ]
            wire1 = Part.makePolygon(points)
            p = Part.Face(wire1)

        if obj.Family == "C":
            lip = getattr(obj, "LipLength", None)
            if lip is None:
                raise ValueError("LipLength property missing for C profile")
            if obj.MakeFillet:
                derived_r = obj.RadiusLarge - obj.Thickness
                if not hasattr(obj, "RadiusSmall") or obj.RadiusSmall != derived_r:
                    obj.RadiusSmall = derived_r
            from freecad.maxproframe.c_profile import build_c_face

            p = build_c_face(
                width=W,
                height=H,
                thickness=TW,
                lip_length=float(lip),
                radius=R,
                make_fillet=bool(obj.MakeFillet),
                w=w,
                h=h,
            )
            wire1 = p.OuterWire

        if obj.Family == "UPE" or obj.Family == "UPN":
            if obj.MakeFillet == False:  # UPE ou UPN sans arrondis

                Yd = 0
                if obj.Family == "UPN":
                    Yd = (W / 4) * math.tan(math.pi * FLANGE_ANGLES["UPN"] / 180)

                p1 = vec(w, h, 0)
                p2 = vec(w, H + h, 0)
                p3 = vec(w + W, H + h, 0)
                p4 = vec(W + w, h, 0)
                p5 = vec(W + w + Yd - TF, h, 0)
                p6 = vec(W + w - Yd - TF, H + h - TW, 0)
                p7 = vec(w + TF + Yd, H + h - TW, 0)
                p8 = vec(w + TF - Yd, h, 0)

                L1 = Part.makeLine(p1, p2)
                L2 = Part.makeLine(p2, p3)
                L3 = Part.makeLine(p3, p4)
                L4 = Part.makeLine(p4, p5)
                L5 = Part.makeLine(p5, p6)
                L6 = Part.makeLine(p6, p7)
                L7 = Part.makeLine(p7, p8)
                L8 = Part.makeLine(p8, p1)

                wire1 = Part.Wire([L1, L2, L3, L4, L5, L6, L7, L8])

            if obj.MakeFillet == True and obj.Family == "UPE":  # UPE avec arrondis

                p1 = vec(w, h, 0)
                p2 = vec(w, H + h, 0)
                p3 = vec(w + W, H + h, 0)
                p4 = vec(W + w, h, 0)
                p5 = vec(W + w - TF + r, h, 0)
                p6 = vec(W + w - TF, h + r, 0)
                p7 = vec(W + w - TF, H + h - TW - R, 0)
                p8 = vec(W + w - TF - R, H + h - TW, 0)
                p9 = vec(w + TF + R, H + h - TW, 0)
                p10 = vec(w + TF, H + h - TW - R, 0)
                p11 = vec(w + TF, h + r, 0)
                p12 = vec(w + TF - r, h, 0)

                C1 = vec(w + TF - r, h + r, 0)
                C2 = vec(w + TF + R, H + h - TW - R, 0)
                C3 = vec(W + w - TF - R, H + h - TW - R, 0)
                C4 = vec(W + w - TF + r, r + h, 0)

                L1 = Part.makeLine(p1, p2)
                L2 = Part.makeLine(p2, p3)
                L3 = Part.makeLine(p3, p4)
                L4 = Part.makeLine(p4, p5)
                L5 = Part.makeLine(p6, p7)
                L6 = Part.makeLine(p8, p9)
                L7 = Part.makeLine(p10, p11)
                L8 = Part.makeLine(p12, p1)

                A1 = Part.makeCircle(r, C1, d, 270, 0)
                A2 = Part.makeCircle(R, C2, d, 90, 180)
                A3 = Part.makeCircle(R, C3, d, 0, 90)
                A4 = Part.makeCircle(r, C4, d, 180, 270)

                wire1 = Part.Wire([L1, L2, L3, L4, A4, L5, A3, L6, A2, L7, A1, L8])

            if obj.MakeFillet == True and obj.Family == "UPN":  # UPN avec arrondis
                angarc = FLANGE_ANGLES["UPN"]
                angrad = math.pi * angarc / 180
                sina = math.sin(angrad)
                cosa = math.cos(angrad)
                tana = math.tan(angrad)

                cot1 = r * sina
                y11 = r - cot1
                cot2 = (H / 2 - r) * tana
                cot3 = cot1 * tana
                x11 = TF - cot2 - cot3
                xc1 = TF - cot2 - cot3 - r * cosa
                yc1 = r
                cot8 = (H / 2 - R - TW + R * sina) * tana
                x10 = TF + cot8
                y10 = H - TW - R + R * sina
                xc2 = cot8 + R * cosa + TF
                yc2 = H - TW - R
                x12 = TF - cot2 - cot3 - r * cosa
                y12 = 0
                x9 = cot8 + R * cosa + TF
                y9 = H - TW
                xc3 = W - xc2
                yc3 = yc2
                xc4 = W - xc1
                yc4 = yc1
                x1 = 0
                y1 = 0
                x2 = 0
                y2 = H
                x3 = W
                y3 = H
                x4 = W
                y4 = 0
                x5 = W - x12
                y5 = 0
                x6 = W - x11
                y6 = y11
                x7 = W - x10
                y7 = y10
                x8 = W - x9
                y8 = y9

                c1 = vec(xc1 + w, yc1 + h, 0)
                c2 = vec(xc2 + w, yc2 + h, 0)
                c3 = vec(xc3 + w, yc3 + h, 0)
                c4 = vec(xc4 + w, yc4 + h, 0)

                p1 = vec(x1 + w, y1 + h, 0)
                p2 = vec(x2 + w, y2 + h, 0)
                p3 = vec(x3 + w, y3 + h, 0)
                p4 = vec(x4 + w, y4 + h, 0)
                p5 = vec(x5 + w, y5 + h, 0)
                p6 = vec(x6 + w, y6 + h, 0)
                p7 = vec(x7 + w, y7 + h, 0)
                p8 = vec(x8 + w, y8 + h, 0)
                p9 = vec(x9 + w, y9 + h, 0)
                p10 = vec(x10 + w, y10 + h, 0)
                p11 = vec(x11 + w, y11 + h, 0)
                p12 = vec(x12 + w, y12 + h, 0)

                A1 = Part.makeCircle(r, c1, d, 270, 0 - angarc)
                A2 = Part.makeCircle(R, c2, d, 90, 180 - angarc)
                A3 = Part.makeCircle(R, c3, d, 0 + angarc, 90)
                A4 = Part.makeCircle(r, c4, d, 180 + angarc, 270)

                L1 = Part.makeLine(p1, p2)
                L2 = Part.makeLine(p2, p3)
                L3 = Part.makeLine(p3, p4)
                L4 = Part.makeLine(p4, p5)
                L5 = Part.makeLine(p6, p7)
                L6 = Part.makeLine(p8, p9)
                L7 = Part.makeLine(p10, p11)
                L8 = Part.makeLine(p12, p1)

                wire1 = Part.Wire([L1, L2, L3, L4, A4, L5, A3, L6, A2, L7, A1, L8])

            p = Part.Face(wire1)

        if (
            obj.Family == "IPE"
            or obj.Family == "IPN"
            or obj.Family == "HEA"
            or obj.Family == "HEB"
            or obj.Family == "HEM"
        ):
            XA1 = W / 2 - TW / 2  # face gauche du web
            XA2 = W / 2 + TW / 2  # face droite du web
            if obj.MakeFillet == False:  # IPE ou IPN sans arrondis
                Yd = 0
                if obj.Family == "IPN":
                    Yd = (W / 4) * math.tan(math.pi * FLANGE_ANGLES[obj.Family] / 180)

                p1 = vec(0 + w, 0 + h, 0)
                p2 = vec(0 + w, TF + h - Yd, 0)
                p3 = vec(XA1 + w, TF + h + Yd, 0)
                p4 = vec(XA1 + w, H - TF + h - Yd, 0)
                p5 = vec(0 + w, H - TF + h + Yd, 0)
                p6 = vec(0 + w, H + h, 0)
                p7 = vec(W + w, H + h, 0)
                p8 = vec(W + w, H - TF + h + Yd, 0)
                p9 = vec(XA2 + w, H - TF + h - Yd, 0)
                p10 = vec(XA2 + w, TF + h + Yd, 0)
                p11 = vec(W + w, TF + h - Yd, 0)
                p12 = vec(W + w, 0 + h, 0)

                L1 = Part.makeLine(p1, p2)
                L2 = Part.makeLine(p2, p3)
                L3 = Part.makeLine(p3, p4)
                L4 = Part.makeLine(p4, p5)
                L5 = Part.makeLine(p5, p6)
                L6 = Part.makeLine(p6, p7)
                L7 = Part.makeLine(p7, p8)
                L8 = Part.makeLine(p8, p9)
                L9 = Part.makeLine(p9, p10)
                L10 = Part.makeLine(p10, p11)
                L11 = Part.makeLine(p11, p12)
                L12 = Part.makeLine(p12, p1)

                wire1 = Part.Wire([L1, L2, L3, L4, L5, L6, L7, L8, L9, L10, L11, L12])

            # Parallel flanges with a root fillet at each web corner: IPE and the wide flange HEA, HEB, HEM.
            if obj.MakeFillet == True and obj.Family in ("IPE", "HEA", "HEB", "HEM"):
                p1 = vec(0 + w, 0 + h, 0)
                p2 = vec(0 + w, TF + h, 0)
                p3 = vec(XA1 - R + w, TF + h, 0)
                p4 = vec(XA1 + w, TF + R + h, 0)
                p5 = vec(XA1 + w, H - TF - R + h, 0)
                p6 = vec(XA1 - R + w, H - TF + h, 0)
                p7 = vec(0 + w, H - TF + h, 0)
                p8 = vec(0 + w, H + h, 0)
                p9 = vec(W + w, H + h, 0)
                p10 = vec(W + w, H - TF + h, 0)
                p11 = vec(XA2 + R + w, H - TF + h, 0)
                p12 = vec(XA2 + w, H - TF - R + h, 0)
                p13 = vec(XA2 + w, TF + R + h, 0)
                p14 = vec(XA2 + R + w, TF + h, 0)
                p15 = vec(W + w, TF + h, 0)
                p16 = vec(W + w, 0 + h, 0)

                c1 = vec(XA1 - R + w, TF + R + h, 0)
                c2 = vec(XA1 - R + w, H - TF - R + h, 0)
                c3 = vec(XA2 + R + w, H - TF - R + h, 0)
                c4 = vec(XA2 + R + w, TF + R + h, 0)

                L1 = Part.makeLine(p1, p2)
                L2 = Part.makeLine(p2, p3)
                L3 = Part.makeLine(p4, p5)
                L4 = Part.makeLine(p6, p7)
                L5 = Part.makeLine(p7, p8)
                L6 = Part.makeLine(p8, p9)
                L7 = Part.makeLine(p9, p10)
                L8 = Part.makeLine(p10, p11)
                L9 = Part.makeLine(p12, p13)
                L10 = Part.makeLine(p14, p15)
                L11 = Part.makeLine(p15, p16)
                L12 = Part.makeLine(p16, p1)

                A1 = Part.makeCircle(R, c1, d, 270, 0)
                A2 = Part.makeCircle(R, c2, d, 0, 90)
                A3 = Part.makeCircle(R, c3, d, 90, 180)
                A4 = Part.makeCircle(R, c4, d, 180, 270)

                wire1 = Part.Wire([L1, L2, A1, L3, A2, L4, L5, L6, L7, L8, A3, L9, A4, L10, L11, L12])

            if obj.MakeFillet == True and obj.Family == "IPN":  # IPN avec arrondis
                angarc = FLANGE_ANGLES["IPN"]
                angrad = math.pi * angarc / 180
                sina = math.sin(angrad)
                cosa = math.cos(angrad)
                tana = math.tan(angrad)
                cot1 = W / 4 * tana  # 1,47
                cot2 = TF - cot1  # 4,42
                cot3 = r * cosa  # 1,98
                cot4 = r - cot3 * tana  # 1,72
                cot5 = cot4 * tana  # 0,24
                cot5 = cot2 + cot5  # 4,66
                cot6 = R * sina  # 0,55
                cot7 = W / 4 - R - TW / 2  # 4,6
                cot8 = cot6 + cot7  # 5,15
                cot9 = cot7 * tana  # 0,72
                cot10 = R * cosa  # 3,96

                xc1 = r
                yc1 = cot5 - cot3
                c1 = vec(xc1 + w, yc1 + h, 0)

                xc2 = W / 2 - TW / 2 - R
                yc2 = cot9 + TF + cot10
                c2 = vec(xc2 + w, yc2 + h, 0)

                xc3 = xc2
                yc3 = H - yc2
                c3 = vec(xc3 + w, yc3 + h, 0)

                xc4 = xc1
                yc4 = H - yc1
                c4 = vec(xc4 + w, yc4 + h, 0)

                xc5 = W - xc1
                yc5 = yc4
                c5 = vec(xc5 + w, yc5 + h, 0)

                xc6 = W - xc2
                yc6 = yc3
                c6 = vec(xc6 + w, yc6 + h, 0)

                xc7 = xc6
                yc7 = yc2
                c7 = vec(xc7 + w, yc7 + h, 0)

                xc8 = xc5
                yc8 = yc1
                c8 = vec(xc8 + w, yc8 + h, 0)

                A1 = Part.makeCircle(r, c1, d, 90 + angarc, 180)
                A2 = Part.makeCircle(R, c2, d, 270 + angarc, 0)
                A3 = Part.makeCircle(R, c3, d, 0, 90 - angarc)
                A4 = Part.makeCircle(r, c4, d, 180, 270 - angarc)
                A5 = Part.makeCircle(r, c5, d, 270 + angarc, 0)
                A6 = Part.makeCircle(R, c6, d, 90 + angarc, 180)
                A7 = Part.makeCircle(R, c7, d, 180, 270 - angarc)
                A8 = Part.makeCircle(r, c8, d, 0, 90 - angarc)

                xp1 = 0
                yp1 = 0
                p1 = vec(xp1 + w, yp1 + h, 0)

                xp2 = 0
                yp2 = cot5 - cot3
                p2 = vec(xp2 + w, yp2 + h, 0)

                xp3 = cot4
                yp3 = cot5
                p3 = vec(xp3 + w, yp3 + h, 0)

                xp4 = W / 4 + cot8
                yp4 = TF + cot9
                p4 = vec(xp4 + w, yp4 + h, 0)

                xp5 = W / 2 - TW / 2
                yp5 = yc2
                p5 = vec(xp5 + w, yp5 + h, 0)

                xp6 = xp5
                yp6 = H - yp5
                p6 = vec(xp6 + w, yp6 + h, 0)

                xp7 = xp4
                yp7 = H - yp4
                p7 = vec(xp7 + w, yp7 + h, 0)

                xp8 = xp3
                yp8 = H - yp3
                p8 = vec(xp8 + w, yp8 + h, 0)

                xp9 = xp2
                yp9 = H - yp2
                p9 = vec(xp9 + w, yp9 + h, 0)

                xp10 = xp1
                yp10 = H
                p10 = vec(xp10 + w, yp10 + h, 0)

                xp11 = W
                yp11 = H
                p11 = vec(xp11 + w, yp11 + h, 0)

                xp12 = xp11
                yp12 = yp9
                p12 = vec(xp12 + w, yp12 + h, 0)

                xp13 = W - xp8
                yp13 = yp8
                p13 = vec(xp13 + w, yp13 + h, 0)

                xp14 = W - xp7
                yp14 = yp7
                p14 = vec(xp14 + w, yp14 + h, 0)

                xp15 = W - xp6
                yp15 = yp6
                p15 = vec(xp15 + w, yp15 + h, 0)

                xp16 = W - xp5
                yp16 = yp5
                p16 = vec(xp16 + w, yp16 + h, 0)

                xp17 = W - xp4
                yp17 = yp4
                p17 = vec(xp17 + w, yp17 + h, 0)

                xp18 = W - xp3
                yp18 = yp3
                p18 = vec(xp18 + w, yp18 + h, 0)

                xp19 = W - xp2
                yp19 = yp2
                p19 = vec(xp19 + w, yp19 + h, 0)

                xp20 = W
                yp20 = 0
                p20 = vec(xp20 + w, yp20 + h, 0)

                L1 = Part.makeLine(p1, p2)
                L2 = Part.makeLine(p3, p4)
                L3 = Part.makeLine(p5, p6)
                L4 = Part.makeLine(p7, p8)
                L5 = Part.makeLine(p9, p10)
                L6 = Part.makeLine(p10, p11)
                L7 = Part.makeLine(p11, p12)
                L8 = Part.makeLine(p13, p14)
                L9 = Part.makeLine(p15, p16)
                L10 = Part.makeLine(p17, p18)
                L11 = Part.makeLine(p19, p20)
                L12 = Part.makeLine(p20, p1)

                wire1 = Part.Wire([L1, A1, L2, A2, L3, A3, L4, A4, L5, L6, L7, A5, L8, A6, L9, A7, L10, A8, L11, L12])

            p = Part.Face(wire1)

        if obj.Family == "Round Bar":
            c = vec(W / 2 + w, H / 2 + h, 0)
            A1 = Part.makeCircle(H / 2, c, d, 0, 360)
            wire1 = Part.Wire([A1])
            p = Part.Face(wire1)

        if obj.Family == "Pipe":
            c = vec(W / 2 + w, H / 2 + h, 0)
            A1 = Part.makeCircle(H / 2, c, d, 0, 360)
            A2 = Part.makeCircle((H / 2) - TW, c, d, 0, 360)
            wire1 = Part.Wire([A1])
            wire2 = Part.Wire([A2])
            p1 = Part.Face(wire1)
            p2 = Part.Face(wire2)
            p = p1.cut(p2)

        if obj.Family == "Custom Profile":
            p = custom_section_face

        if obj.Family == "V-Slot":
            if H == 20.0 and W == 20.0:
                p = vslot20x20()
            elif H == 20.0 and W == 40.0:
                p = vslot20x40()
            elif H == 20.0 and W == 60.0:
                p = vslot20x60()
            elif H == 20.0 and W == 80.0:
                p = vslot20x80()
            else:
                raise ValueError("Unknown V-Slot H/W")

        if obj.Family == "T-Slot":
            if H == 20.0 and W == 20.0:
                p = tslot20x20()
            else:
                raise ValueError("Unknown T-Slot H/W")

        if obj.Family == "T-Slot 3-Slots":
            if H == 20.0 and W == 20.0:
                p = tslot20x20_three_slot()
            else:
                raise ValueError("Unknown T-Slot 3-Slots H/W")

        if obj.Family == "T-Slot 2-Slots":
            if H == 20.0 and W == 20.0:
                p = tslot20x20_two_slot()
            else:
                raise ValueError("Unknown T-Slot 2-Slots H/W")

        if obj.Family == "T-Slot 2-Slots Opp":
            if H == 20.0 and W == 20.0:
                p = tslot20x20_two_slot_opp()
            else:
                raise ValueError("Unknown T-Slot 2-Slots Opp H/W")

        if obj.Family == "T-Slot 1-Slot":
            if H == 20.0 and W == 20.0:
                p = tslot20x20_one_slot()
            else:
                raise ValueError("T-Slot 1-Slot H/W")

        if obj.Family in FIXED_SECTION_FAMILIES or obj.Family == "Custom Profile":
            p = p.copy()
            p.translate(vec(w - p.BoundBox.XMin, h - p.BoundBox.YMin, 0))

        mirror_h = getattr(obj, "MirrorH", False)
        mirror_v = getattr(obj, "MirrorV", False)
        center_pt = vec(W / 2 + w, H / 2 + h, 0)
        if mirror_h:
            p = p.mirror(center_pt, vec(1, 0, 0))
        if mirror_v:
            p = p.mirror(center_pt, vec(0, 1, 0))

        if _section_only:
            # The 2D panel supplies a detached parameter snapshot, without mirrors. Return
            # the same complete section used by extrusion (including bores), not wire1 or
            # the legacy zero-length preview. Never attach or recompute a document.
            return p.copy()

        turns, corner, hc = bevel_turns(obj), vec(w, h, 0), 10 * max(H, W)
        taped = None
        if bent:
            bar = _bar_maker(p, turns, hc, corner)
            obj.positionBySupport()
            try:
                # The path in the profile's frame: the section sits at its end A.
                up = welded = _welded_up(obj)
                if up is None:
                    up = _upward(obj, next(run.axis for run in runs if run.bent))
                roll, placement = bending_roll(obj, up)
                local = placement.inverse()
                runs = [run.placed(local) for run in runs]
                solid, developed, bends, taped = self._bent_shape(obj, p, runs, closed, bar)
            except Exception:
                obj.Placement = pl
                raise
            if welded is None:
                _leave_path(obj, roll)
            _set_roll(obj, roll)
            obj.ProfileLength = developed
            obj.ApproxWeight = obj.LinearWeight * developed / 1000
            obj.Price = obj.UnitPrice * developed / 1000
            radii, angles = zip(*bends)
            if len(runs) == 1:
                _set_bend(obj, {"BendRadius": radii[0], "BendAngle": angles[0]})
            else:
                _set_bend(obj, {"BendRadii": list(radii), "BendAngles": list(angles)})
            obj.Shape = solid

        elif L:
            p = p.copy()
            p.translate(vec(0, 0, -obj.OffsetA))
            ProfileFull = p.extrude(vec(0, 0, L))

            if any(degrees for end in turns for _, degrees in end):  # make the bevels:
                # "B" side
                ProfileExt = ProfileFull.fuse(p.extrude(vec(0, 0, L + hc / 4)))
                ProfileCut = ProfileExt.cut(_bevel_box(turns[1], 1, L - obj.OffsetA, hc, corner))

                # "A" side
                ProfileExt = ProfileCut.fuse(p.extrude(vec(0, 0, -hc / 4)))
                ProfileCut = ProfileExt.cut(_bevel_box(turns[0], 0, -obj.OffsetA, hc, corner))

                ProfileFull = ProfileCut.removeSplitter()

                # if wire2: obj.Shape = Part.Compound([wire1,wire2])  # OCC Sweep doesn't be able hollow shape yet :-(

            obj.Shape = ProfileFull

        elif obj.Family == "Custom Profile":
            # Bake the section transform before restoring the object's placement below.
            # Otherwise a face's translated placement is replaced by the profile placement.
            section_transform = p.Placement.toMatrix()
            p.Placement = App.Placement()
            obj.Shape = p.transformGeometry(section_transform)

        else:
            # Anchor already applied when building wire1; mirror only
            if mirror_h:
                wire1 = wire1.mirror(center_pt, vec(1, 0, 0))
            if mirror_v:
                wire1 = wire1.mirror(center_pt, vec(0, 1, 0))
            obj.Shape = Part.Face(wire1)

        if not bent:
            _set_bend(obj, {})
            if is_profile_path(edge):  # Else its path is gone: it stays as it was.
                roll, up = 0.0, _welded_up(obj)
                if up is None:
                    _leave_path(obj, roll)
                else:
                    obj.positionBySupport()
                    roll, _ = bending_roll(obj, up)
                _set_roll(obj, roll)

        self._update_structure_data(obj, taped)

        obj.Placement = pl
        obj.positionBySupport()
        obj.recompute()

    def bent_parts(self, obj):
        """(section, runs, closed) of the bent profile ``obj``, as ``execute`` sweeps them: in its frame, without its
        offsets. Its last recompute left it valid."""
        runs, closed = bent_path(obj)
        local = obj.Placement.inverse()
        return self.execute(obj, _section_only=True), [run.placed(local) for run in runs], closed

    def end_bar(self, obj, section, miters):
        """The bar(low, high, *ends) (_bar_maker) of the bent profile ``obj``, its ends cut by ``miters`` too."""
        size = 10 * max(obj.ProfileWidth, obj.ProfileHeight)
        return _bar_maker(section, bevel_turns(obj), size, section_shift(obj), miters)

    def mitered(self, obj, miters):
        """(solid, taped length) of the bent profile ``obj`` with its ends cut by ``miters`` (_bar_maker), the solid in
        the coordinates of its container. ValueError as _bent_shape. Sets nothing."""
        section, runs, closed = self.bent_parts(obj)
        solid, _, _, taped = self._bent_shape(obj, section, runs, closed, self.end_bar(obj, section, miters), miters)
        solid.transformShape(obj.Placement.toMatrix(), True)
        return solid, taped

    def _bent_shape(self, obj, section, runs, closed, bar, miters=None):
        """(solid, length to cut, bends, taped length) of ``section`` swept along ``runs`` (bent_path, in the frame
        of the profile), the first one longer by OffsetA and the last one by OffsetB. The bends are (radius, angle in
        degrees), from end A to end B; consecutive arcs of one bend (Run.goes_on) are one. The taped length is that of
        the longest side of the straight bar with its bevels, None without them; ``bar`` (execute) makes that bar, or an
        end of it, and cuts the ``miters`` too (_bar_maker). Both lengths have what the K-factor of ``obj`` adds to its
        bends (Run.cut_gain); the solid and the bends are as drawn. Sets nothing.

        The offsets are lengths on the neutral axis: they add to the cut length as on a straight profile (L12).
        ValueError naming ``obj`` when they leave nothing of an end or a bend of more than a full turn, or make the
        ends of a closed path overlap; when the K-factor leaves nothing of a bend; when the section reaches the axis of
        a bend; when the path crosses itself; when a bevel does not fit in the straight of its end (_beveled_ends).
        """
        faces = section.Faces
        area = sum(face.Area for face in faces)
        centroid = sum((face.CenterOfMass * face.Area for face in faces), App.Vector()) * (1 / area)
        texts = [f"{name} ({getattr(obj, name):g} mm)" for name in ("OffsetA", "OffsetB")]
        both = f"{obj.Label}: {texts[0]} and {texts[1]}"
        if closed and obj.OffsetA + obj.OffsetB > EDGE_EPSILON:
            raise ValueError(f"{both} overlap at the joint of its closed path")
        names = obj.Target[1]  # A closed path starts and ends in the middle of its first edge.
        last = len(runs) - 1
        flat, first, frame = section, section, App.Placement()
        bends, swept, developed, gained = [], [], 0, 0
        for index, run in enumerate(runs):
            if not run.clears(section):
                raise ValueError(axis_reached(obj.Label, names[index % len(names)], run, section))
            # Neutral axis (L4): the axis through the section centroid, at its distance from the arc axis.
            radius = run.radius_of(centroid)
            centroid = run.point(centroid, run.size)
            before = obj.OffsetA if index == 0 else 0
            after = obj.OffsetB if index == last else 0
            length = radius * run.size + before + after
            if length <= EDGE_EPSILON:
                if last == 0:
                    raise ValueError(
                        f"{both} leave no bend: together they take off its {radius * run.size:g} mm or more"
                    )
                raise ValueError(
                    f"{obj.Label}: {texts[0 if before else 1]} takes off all of the {radius * run.size:g} mm of the "
                    f"path edge {names[index % len(names)]}"
                )
            if run.bent and length - radius * 2 * math.pi > EDGE_EPSILON:
                subject = f"{both} leave" if last == 0 else f"{obj.Label}: {texts[0 if before else 1]} leaves"
                raise ValueError(f"{subject} a bend of more than 360 degrees")
            swept.append(run.extended(before, after, radius))
            if index == 0:
                first, frame = run.carry(section, -before / radius), run.carry_frame(frame, -before / radius)
            gain = swept[-1].cut_gain(section if index else first, bend_k_factor(obj))
            if length + gain <= EDGE_EPSILON:
                raise ValueError(
                    translate(
                        "MaxProFrame",
                        "{}: with a K-factor of {} nothing is left of the bend at {} to cut: make it larger than {}",
                    ).format(
                        obj.Label,
                        f"{obj.BendKFactor:g}",
                        names[index % len(names)],
                        f"{NOMINAL_K - radius / run.depth_of(section):g}",
                    )
                )
            gained += gain
            section = run.carry(section, run.size)
            if run.bent:
                angle = swept[-1].size
                if index and run.goes_on(runs[index - 1]):
                    # One bend drawn as several arcs: its length over its angle.
                    before, turned = bends.pop()
                    angle += turned
                    radius = (before * turned + length) / angle
                bends.append((radius, angle))
            developed += length
        end = runs[last].point(runs[last].start, runs[last].size)
        loop = (end - runs[0].start).Length <= JOIN_GAP
        beveled = self._beveled_ends(obj, flat, bent_ends(swept, frame), closed, bar, miters or {})
        crossed = overlap(swept, first, loop) or self._tip_overlap(first, swept, beveled, loop, bar)
        if crossed is not None:
            at = " and ".join(names[index % len(names)] for index in crossed)
            raise ValueError(f"{obj.Label}: its path crosses or overlaps itself: the bent piece goes through {at}")
        solid = self._swept_solid(first, swept, closed and abs(obj.OffsetA + obj.OffsetB) <= EDGE_EPSILON, beveled)
        volume, taped = area * developed, None
        if beveled:
            whole = bar(0, developed, 0, 1)
            volume = whole.Volume
            if all(edge.isClosed() for edge in flat.Edges):  # A round section has no side: it is taped tip to tip.
                taped = whole.optimalBoundingBox(False).ZLength
            else:
                taped = longest_side(whole, vec(0, 0, 1))
            taped += gained
        if solid is None or abs(solid.Volume / volume - 1) > VOLUME_TOLERANCE:
            raise ValueError(f"{obj.Label}: no valid solid of its section can be made along its path")
        return _by_order(solid), developed + gained, [(radius, math.degrees(angle)) for radius, angle in bends], taped

    def _beveled_ends(self, obj, section, ends, closed, bar, miters):
        """{end: (BentEnd, solid)} of the ``ends`` (0: A, 1: B) of a bent piece that have a bevel or one of the ``miters``
        (_bar_maker): ``solid`` is all of the straight run there, with its cuts, as that of a straight profile (``bar``),
        in the frame of the end.

        ValueError naming ``obj`` when the piece is ``closed``, and when a cut does not fit in the straight run.
        """
        beveled = {}
        for index, (name, end, normal) in enumerate(zip("AB", ends, cut_normals(obj))):
            planes, extended = miters.get(index, ((), False))
            for slope, past in planes:
                depth = _reach_across(section, slope) - past
                # A square cut as long as the straight run leaves the end in the bend.
                if depth > end.straight + (EDGE_EPSILON if abs(slope) > SQUARE_CUT else -EDGE_EPSILON):
                    raise ValueError(
                        translate(
                            "MaxProFrame",
                            "{}: the cut at end {} goes {} mm into the piece, which has {} mm of straight there: "
                            "an end is cut on a straight run only, make it longer",
                        ).format(obj.Label, name, f"{depth:g}", f"{end.straight:g}")
                    )
            tilt = 0 if extended else math.hypot(normal.x, normal.y)
            if tilt < SQUARE_CUT and not planes:
                continue
            if closed:
                raise ValueError(
                    f"{obj.Label}: its path is closed: its two ends meet at one joint, where a bevel at end {name} "
                    "cannot be cut"
                )
            depth = max(_reach_across(section, cut_slope(normal)), 0) if tilt else 0
            if not end.edges or depth > end.straight + EDGE_EPSILON:
                raise ValueError(
                    f"{obj.Label}: the bevel at end {name} goes {depth:g} mm into the piece, which has "
                    f"{end.straight:g} mm of straight there: a bevel is cut on a straight run only, make it longer"
                )
            low, high = (-end.straight, 0) if index else (0, end.straight)
            beveled[index] = end, bar(low, high, index)
        return beveled

    def _tip_overlap(self, section, runs, beveled, loop, bar):
        """Indexes of the end run and of another one of ``runs`` that the tip a bevel leaves past its end goes into, or
        None. As ``overlap``, which looks at the path without its ``beveled`` ends (_beveled_ends)."""
        if not beveled:
            return None
        solids = []
        for run in runs:
            solids.append(run.sweep(section))
            section = run.carry(section, run.size)
        own = {}
        for index, (end, solid) in beveled.items():
            own[index] = range(len(runs) - end.edges, len(runs)) if index else range(end.edges)
            for at in own[index]:
                solids[at] = solid.transformed(end.frame.toMatrix())
        for index, (end, _) in beveled.items():
            tip = bar(0, 0, index).transformed(end.frame.toMatrix())
            for at, other in enumerate(solids):
                corner = own.get(1 - index, (0 if index else len(runs) - 1,))  # Where the two ends of a loop meet.
                if at in own[index] or loop and at in corner:
                    continue
                if not tip.Solids or not tip.BoundBox.intersect(other.BoundBox):
                    continue
                shared = tip.common(other)
                if 2 * shared.Volume > TIP_DEPTH * shared.Area:
                    return tuple(sorted((at, len(runs) - 1 if index else 0)))
        return None

    def _swept_solid(self, section, runs, closed, beveled):
        """The solid of ``section`` along ``runs``, with no end faces when ``closed``, and the runs of its ``beveled``
        ends (_beveled_ends) as they are there; None when it is not valid.

        Sewn from its faces, which share the edges of the section between two runs: a fusion of the runs would look for
        intersections of faces that only touch, and may never end (B1). The faces are given in one order, side by side
        of the section along the path, so their names stay across recomputes; also those of a beveled end, whose cut goes
        last as its square face does.
        """
        if len(runs) == 1:
            solid = runs[0].sweep(section)
        else:
            sections = [section]
            for run in runs:
                sections.append(run.carry(sections[-1], run.size))
            corners = zip(section.Vertexes, sections[-1].Vertexes)
            if closed and any((a.Point - b.Point).Length > SEW_TOLERANCE for a, b in corners):
                # Round a path in space the section comes back turned: its ends face each other across the joint.
                run = runs[-1].extended(0, -JOINT_OPENING, runs[-1].radius_of(sections[-2].Faces[0].CenterOfMass))
                runs, closed = [*runs[:-1], run], False
                sections[-1] = run.carry(sections[-2], run.size)
            caps, inner = [section.Faces, sections[-1].Faces], [0, len(runs)]
            for index, (end, solid) in beveled.items():
                joint = -end.straight if index else end.straight
                # Without the face it has at the joint with the bend.
                faces = [face for face in solid.Faces if abs(face.CenterOfMass.z - joint) > SEW_TOLERANCE]
                caps[index] = [face.transformed(end.frame.toMatrix()) for face in faces]
                inner[index] += -end.edges if index else end.edges
            sides = []
            for index in range(len(section.Wires)):
                swept = [run.sweep(at.Wires[index]).Faces for run, at in zip(runs, sections)]
                kept = swept[slice(*inner)]
                for end in beveled:
                    # The run next to the bend: the sides of the whole end start there.
                    whole = swept[inner[1] if end else inner[0] - 1]
                    own = _sides_at(sections[inner[end]].Wires[index], whole, caps[end])
                    caps[end] = [face for face in caps[end] if not any(face.isSame(side) for side in own)]
                    kept.insert(len(kept) if end else 0, own)
                sides += kept
            ends = [] if closed else [*caps[0], *caps[1]]
            shell = Part.Compound([face for faces in sides for face in faces] + ends)
            shell.sewShape()
            if not shell.Shells or not all(part.isClosed() for part in shell.Shells):
                return None
            # A closed path leaves the outline and each hole a shell of its own: the holes face inward.
            outer, *holes = sorted((Part.Solid(part) for part in shell.Shells), key=lambda part: -part.Volume)
            if holes:
                holes = [hole.Shells[0].reversed() for hole in holes]
                outer = Part.Solid(Part.Compound([outer.Shells[0], *holes]))
            solid = outer
        return solid if solid.isValid() and len(solid.Solids) == 1 else None

    def _validate_and_build_custom_section(self, obj):
        source = getattr(obj, "CustomProfile", None)
        return build_custom_section_face(source)

    def _validate_angle_fillets(self, obj):
        if getattr(obj, "Family", None) not in ("Equal Leg Angles", "Unequal Leg Angles"):
            return
        if not bool(getattr(obj, "MakeFillet", False)):
            return

        R = getattr(obj, "RadiusLarge", 0.0)
        r = getattr(obj, "RadiusSmall", 0.0)
        W = getattr(obj, "ProfileWidth", 0.0)
        H = getattr(obj, "ProfileHeight", 0.0)
        TW = getattr(obj, "Thickness", 0.0)

        if not math.isfinite(R):
            raise ValueError(f"RadiusLarge must be a finite number, got {R}")
        if not math.isfinite(r):
            raise ValueError(f"RadiusSmall must be a finite number, got {r}")
        if R < 0:
            raise ValueError(f"RadiusLarge cannot be negative, got {R}")
        if R == 0:
            raise ValueError(f"RadiusLarge must be greater than zero for filleted angle profiles, got {R}")
        if r < 0:
            raise ValueError(f"RadiusSmall cannot be negative, got {r}")
        if r == 0:
            raise ValueError(f"RadiusSmall must be greater than zero for filleted angle profiles, got {r}")

        if r - TW > EDGE_EPSILON:
            raise ValueError(f"RadiusSmall ({r}) cannot exceed Thickness ({TW}) for filleted angle profiles")

        min_dim = min(W, H)
        available = min_dim - TW
        if (R + r) - available > EDGE_EPSILON:
            raise ValueError(
                f"Fillet radii overlap: RadiusLarge ({R}) + RadiusSmall ({r}) = {R + r} "
                f"exceeds available leg length min(ProfileWidth={W}, ProfileHeight={H}) - Thickness ({TW}) = {available}"
            )

    def _update_structure_data(self, obj, taped=None):
        if obj.Family == "Custom Profile":
            obj.ProfileWidth = obj.CustomProfile.Shape.BoundBox.XLength
            obj.ProfileHeight = obj.CustomProfile.Shape.BoundBox.YLength

        obj.Width = obj.ProfileWidth
        obj.Height = obj.ProfileHeight

        # ``taped``: the length of a bent piece whose bevels leave it longer than its path.
        obj.Length = length_along_normal(obj) if taped is None else taped
        cut_angles = get_readable_cutting_angles(
            getattr(obj, "BevelACutY", "N/A"),
            getattr(obj, "BevelACutX", "N/A"),
            getattr(obj, "BevelBCutY", "N/A"),
            getattr(obj, "BevelBCutX", "N/A"),
        )

        obj.CuttingAngleA = cut_angles[0]
        obj.CuttingAngleB = cut_angles[1]

    def run_compatibility_migrations(self, obj):
        if getattr(obj, "Family", None) == "C" and not hasattr(obj, "LipLength"):
            obj.addProperty(
                "App::PropertyFloat",
                "LipLength",
                "Profile",
                "Lip length for C profiles",
            ).LipLength = 0.0

    def onDocumentRestored(self, obj):
        if getattr(obj, "Family", None) == "C":
            if not hasattr(obj, "LipLength"):
                obj.addProperty(
                    "App::PropertyFloat",
                    "LipLength",
                    "Profile",
                    "Lip length for C profiles",
                ).LipLength = 0.0
        if "BendKFactor" not in obj.PropertiesList:
            touched = "Touched" in obj.State
            _add_bend_k_factor(obj)
            if not touched:
                obj.purgeTouched()
        # Profiles saved with their tip-to-tip length open with their longest side.
        if not hasattr(obj, "BendRadii"):  # A bent piece never had one: its shape does not tell its length.
            restore_length(obj)
        # Profiles saved with a local link to their section open with a global one.
        restore_custom_profile_link(obj, read_only=False)
        restore_view(obj)


class ViewProviderProfile:
    def __init__(self, vobj):
        """Set this object to the proxy object of the actual view provider"""
        vobj.Proxy = self

    def _ensureHelpers(self):
        shown = coin.SO_SWITCH_NONE
        if hasattr(self, "helpersSwitch") and self.helpersSwitch:
            shown = self.helpersSwitch.whichChild.getValue()  # A selected profile keeps its markers.
            self.ViewObject.RootNode.removeChild(self.helpersSwitch)
            self.helpersSwitch = None

        self.helpersSwitch = coin.SoSwitch()
        self.helpersSwitch.whichChild = shown

        sph_d = max(self.Object.Width.Value, self.Object.Height.Value) / 6
        font_size = int(1.4 * max(self.Object.Width.Value, self.Object.Height.Value))

        # Point 1
        self.p1_tr = coin.SoTranslation()
        p1_sep = coin.SoSeparator()
        p1_sep.addChild(self.p1_tr)
        p1_sep.addChild(self._makeSphere(sph_d, (0, 0, 1)))  # blue

        # Point 2
        self.p2_tr = coin.SoTranslation()
        p2_sep = coin.SoSeparator()
        p2_sep.addChild(self.p2_tr)
        p2_sep.addChild(self._makeSphere(sph_d, (1, 0.25, 0)))  # orange

        # Line
        dir_sep = coin.SoSeparator()
        self.dir_coords = coin.SoCoordinate3()
        self.dir_line = coin.SoLineSet()
        dir_sep.addChild(self.dir_coords)
        dir_sep.addChild(self.dir_line)

        self.helpersSwitch.addChild(p1_sep)
        self.helpersSwitch.addChild(p2_sep)
        self.helpersSwitch.addChild(dir_sep)

        # Guides P1
        self.p1_x_sep, self.p1_x_coords = self._makeGuideLine((1, 0, 0))  # red
        self.p1_y_sep, self.p1_y_coords = self._makeGuideLine((0, 1, 0))  # green

        # Guides P2
        self.p2_x_sep, self.p2_x_coords = self._makeGuideLine((1, 0, 0))
        self.p2_y_sep, self.p2_y_coords = self._makeGuideLine((0, 1, 0))

        self.helpersSwitch.addChild(self.p1_x_sep)
        self.helpersSwitch.addChild(self.p1_y_sep)
        self.helpersSwitch.addChild(self.p2_x_sep)
        self.helpersSwitch.addChild(self.p2_y_sep)

        # Label 1
        self.p1_label_tr = coin.SoTranslation()
        p1_label_sep = coin.SoSeparator()
        p1_label_sep.addChild(self.p1_label_tr)

        mat1 = coin.SoMaterial()
        mat1.diffuseColor = (1, 1, 1)
        p1_label_sep.addChild(mat1)

        font1 = coin.SoFont()
        font1.size = font_size
        p1_label_sep.addChild(font1)

        txt1 = coin.SoText2()
        txt1.string = "A"
        p1_label_sep.addChild(txt1)

        # Label 2
        self.p2_label_tr = coin.SoTranslation()
        p2_label_sep = coin.SoSeparator()
        p2_label_sep.addChild(self.p2_label_tr)

        mat2 = coin.SoMaterial()
        mat2.diffuseColor = (1, 1, 1)
        p2_label_sep.addChild(mat2)

        font2 = coin.SoFont()
        font2.size = font_size
        p2_label_sep.addChild(font2)

        txt2 = coin.SoText2()
        txt2.string = "B"
        p2_label_sep.addChild(txt2)

        self.helpersSwitch.addChild(p1_label_sep)
        self.helpersSwitch.addChild(p2_label_sep)

        self.ViewObject.RootNode.addChild(self.helpersSwitch)

    def attach(self, vobj):
        self.ViewObject = vobj
        self.Object = vobj.Object
        self.ObjectName = vobj.Object.Name

        self._ensureHelpers()

        Gui.Selection.addObserver(self)

        self._updatePoints()

    def addSelection(self, doc, obj, sub, pnt):
        try:
            if obj == self.ObjectName:
                self.helpersSwitch.whichChild = coin.SO_SWITCH_ALL
        except Exception as e:
            App.Console.PrintMessage(f"ERROR addSelection {e} / {obj}\n")

    def clearSelection(self, other):
        self.helpersSwitch.whichChild = coin.SO_SWITCH_NONE

    def _makeSphere(self, dia, color):
        sep = coin.SoSeparator()
        mat = coin.SoMaterial()
        mat.diffuseColor = color
        sep.addChild(mat)
        sph = coin.SoSphere()
        sph.radius = dia
        sep.addChild(sph)
        return sep

    def _makeLocalFrame(self, p1, p2):
        # T = edge dir
        T = p2 - p1
        if T.Length == 0:
            return None, None
        T.normalize()

        # Choisir un vecteur "up" pas colinéaire
        up = App.Vector(0, 0, 1)
        if abs(T.dot(up)) > 0.9:
            up = App.Vector(0, 1, 0)

        # U et V dans le plan normal à l'edge
        U = T.cross(up)
        U.normalize()
        V = T.cross(U)
        V.normalize()

        return U, V

    def _makeGuideLine(self, color):
        sep = coin.SoSeparator()

        mat = coin.SoMaterial()
        mat.diffuseColor = color
        sep.addChild(mat)

        coords = coin.SoCoordinate3()
        line = coin.SoLineSet()
        sep.addChild(coords)
        sep.addChild(line)

        return sep, coords

    def _updatePoints(self):
        self._ensureHelpers()

        obj = self.Object
        if not obj or not hasattr(obj, "Target") or not obj.Target:
            return

        edge = obj.Target[0].getSubObject(obj.Target[1][0])
        if len(edge.Vertexes) < 2:
            return
        p1 = edge.Vertexes[1].Point
        p2 = edge.Vertexes[0].Point
        # Attached at its first end, to match the pieces it is welded to.
        if getattr(obj, "MapReversed", False) and obj.MapPathParameter == 0:
            p1, p2 = p2, p1

        # Local coordinates
        inv = obj.Placement.inverse()
        p1l = inv.multVec(p1) - App.Vector(0, 0, obj.OffsetA)
        p2l = inv.multVec(p2) + App.Vector(0, 0, obj.OffsetB)
        offset = App.Vector(0, 0, max(obj.Width.Value, obj.Height.Value) / 2)
        p1_label_pos = p1l - offset
        p2_label_pos = p2l + offset
        path = [p1l, p2l]

        # The bend radii are known once the profile is computed: updateData then draws the path.
        radii = [obj.BendRadius.Value] if hasattr(obj, "BendRadius") else getattr(obj, "BendRadii", ())
        runs = bent_path(obj)[0] if any(radii) else []
        if runs:
            # A bent profile: the ends of its path, past them by OffsetA and OffsetB along it, and the path between.
            runs = [run.placed(inv) for run in runs]
            runs[0] = runs[0].extended(obj.OffsetA, 0, radii[0] if runs[0].bent else 1)
            runs[-1] = runs[-1].extended(0, obj.OffsetB, radii[-1] if runs[-1].bent else 1)
            path = [point for run in runs for point in run.points()]
            p1l, p2l = path[0], path[-1]
            p1_label_pos = p1l - runs[0].ahead * offset.z
            p2_label_pos = p2l + runs[-1].ahead_at(runs[-1].size) * offset.z

        # Spheres
        self.p1_tr.translation.setValue(p1l.x, p1l.y, p1l.z)
        self.p2_tr.translation.setValue(p2l.x, p2l.y, p2l.z)

        self.p1_label_tr.translation.setValue(p1_label_pos.x, p1_label_pos.y, p1_label_pos.z)
        self.p2_label_tr.translation.setValue(p2_label_pos.x, p2_label_pos.y, p2_label_pos.z)

        # Normal Line
        self.dir_coords.point.setValues(0, len(path), [(point.x, point.y, point.z) for point in path])

        # Coord system
        L = max(obj.Width.Value, obj.Height.Value)

        self.p1_x_coords.point.setValues(
            0,
            2,
            [
                (p1l.x, p1l.y, p1l.z),
                (p1l.x + L, p1l.y, p1l.z),
            ],
        )

        self.p1_y_coords.point.setValues(
            0,
            2,
            [
                (p1l.x, p1l.y, p1l.z),
                (p1l.x, p1l.y + L, p1l.z),
            ],
        )

        self.p2_x_coords.point.setValues(
            0,
            2,
            [
                (p2l.x, p2l.y, p2l.z),
                (p2l.x + L, p2l.y, p2l.z),
            ],
        )

        self.p2_y_coords.point.setValues(
            0,
            2,
            [
                (p2l.x, p2l.y, p2l.z),
                (p2l.x, p2l.y + L, p2l.z),
            ],
        )

    def updateData(self, fp, prop):
        if prop in ["Target", "OffsetA", "OffsetB", "RotationAngle", "BendRoll", "BendRadius", "BendRadii"]:
            try:
                self._updatePoints()
            except Exception:
                App.Console.PrintMessage(
                    f"Can't update profile {fp.Label} and helper in 3D, maybe linked to a migration\n"
                )

    def getDisplayModes(self, obj):
        """Return a list of display modes."""
        modes = []
        return modes

    def getDefaultDisplayMode(self):
        return "Flat Lines"

    def setDisplayMode(self, mode):
        """Map the display mode defined in attach with those defined in getDisplayModes.
        Since they have the same names nothing needs to be done. This method is optional.
        """
        return mode

    def claimChildren(self):
        return []

    def onChanged(self, vp, prop):
        """Print the name of the property that has changed"""
        # App.Console.PrintMessage("Change {} property: {}\n".format(str(vp), str(prop)))
        pass

    def onDelete(self, vobj, subelements):
        Gui.Selection.removeObserver(self)
        self.ViewObject.RootNode.removeChild(self.helpersSwitch)

        self.helpersSwitch = None

        return True

    def getIcon(self):
        """Return the icon in XMP format which will appear in the tree view. This method is optional
        and if not defined a default icon is shown.
        """
        return """
                /* XPM */
                static char * profile_xpm[] = {
                "16 16 15 1",
                " 	c None",
                ".	c #000000",
                "+	c #170000",
                "@	c #2E5DA2",
                "#	c #E8A200",
                "$	c #00172E",
                "%	c #A27400",
                "&	c #FFB900",
                "*	c #8B7400",
                "=	c #001717",
                "-	c #D1A200",
                ";	c #B98B00",
                ">	c #17172E",
                ",	c #2E1700",
                "'	c #171700",
                "                ",
                "                ",
                "                ",
                "                ",
                "  ....+.......  ",
                " .@@@@@@@@@@.#. ",
                " .@@@@@@@@@$%&* ",
                " =@@@@@@@@@$-&;.",
                " =@@@@@@@@@>-&;.",
                " >@@@@@@@@@=-&;.",
                " >@@@@@@@@@$%&* ",
                " .@@@@@@@@@@.-, ",
                "  '..'.+...'.'  ",
                "                ",
                "                ",
                "                "};
        	"""

    def dumps(self):
        return {}

    def loads(self, state):
        return

    def setEdit(self, vobj, mode):
        if mode != 0:
            return None

        if Gui.Control.activeDialog():
            App.Console.PrintMessage("MaxProFrame: close the active task dialog before editing a profile.\n")
            return False

        import freecad.maxproframe.edit_profile_tool

        taskd = freecad.maxproframe.edit_profile_tool.EditProfileTaskPanel(self.Object)
        Gui.Control.showDialog(taskd)
        return True

    def unsetEdit(self, vobj, mode):
        if mode != 0:
            return None

        # self.helpersSwitch.whichChild = coin.SO_SWITCH_NONE

        Gui.Control.closeDialog()
        return True

    def edit(self):
        Gui.ActiveDocument.setEdit(self.Object, 0)


class ViewProviderCustomProfile(ViewProviderProfile):
    def getIcon(self):
        """Return the icon in XMP format which will appear in the tree view. This method is optional
        and if not defined a default icon is shown.
        """
        return """
            /* XPM */
            static char * custom_profile_xpm[] = {
            "16 16 44 1",
            " 	c None",
            ".	c #3463A1",
            "+	c #3465A4",
            "@	c #3464A1",
            "#	c #836628",
            "$	c #FBBC00",
            "%	c #304461",
            "&	c #335C92",
            "*	c #BC8D00",
            "=	c #FFBF00",
            "-	c #324C72",
            ";	c #32619D",
            ">	c #3364A2",
            ",	c #335888",
            "'	c #CF9B00",
            ")	c #B88A00",
            "!	c #1F6267",
            "~	c #27557E",
            "{	c #335889",
            "]	c #CE9B00",
            "^	c #3362A0",
            "/	c #2D578E",
            "(	c #06AE25",
            "_	c #0E9739",
            ":	c #2E5A93",
            "<	c #32619E",
            "[	c #3465A3",
            "}	c #335D93",
            "|	c #BA8C00",
            "1	c #274C7B",
            "2	c #088D24",
            "3	c #03BB1F",
            "4	c #00D61E",
            "5	c #00D41E",
            "6	c #03BC1F",
            "7	c #0A7D27",
            "8	c #3464A2",
            "9	c #7E632C",
            "0	c #FABB00",
            "a	c #03C01F",
            "b	c #00D81E",
            "c	c #05AB20",
            "d	c #01D21E",
            "e	c #01D31E",
            "                ",
            "                ",
            "                ",
            "                ",
            "                ",
            "  .++++++++@#$  ",
            " %+++++++++&*=  ",
            " -+++;>++++,'=) ",
            " -+++!~++++{]=) ",
            "  +^/(_:<[+}|=  ",
            "  1234567/+890  ",
            "    abb         ",
            "    cde         ",
            "                ",
            "                ",
            "                "};
        	"""

    def edit(self):
        pass
