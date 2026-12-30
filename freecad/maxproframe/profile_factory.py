"""Headless creation of profiles and catalog queries, for scripts and agents (no Qt, no FreeCADGui).

Units: lengths in mm, angles in degrees, linear weights in kg/m. A reference to a path is a document object (or its
Name) plus sub-element names such as "Edge3". Nothing here opens a transaction or recomputes: the caller owns both.
"""

import math
from collections.abc import Iterable, Sequence

import FreeCAD as App

import freecad.maxproframe._utils as ffu
from freecad.maxproframe.ff_tools import move_profile_to_parent_if_supported, nearest_group
from freecad.maxproframe.library_manager import LibraryManager, get_canonical_family
from freecad.maxproframe.parametric_line import ParametricLine
from freecad.maxproframe.profile import (
    ANCHOR_X,
    ANCHOR_Y,
    FIXED_SECTION_FAMILIES,
    PROFILE_COLOR,
    Profile,
    ViewProviderCustomProfile,
    ViewProviderProfile,
)
from freecad.maxproframe.profile_chain import JOIN_GAP, JOIN_KINK, Piece, apart, group_edges

# Catalog size keys and the dimension names of make_profile(dims=...) and find_profiles() entries.
CATALOG_DIMS = {
    "Width": "width",
    "Height": "height",
    "Thickness": "thickness",
    "Flange Thickness": "flange_thickness",
    "Radius1": "radius1",
    "Radius2": "radius2",
    "Lip Length": "lip_length",
    "Weight": "weight",
}
DIM_NAMES = tuple(CATALOG_DIMS.values())

_HOLLOW = ("width", "height", "thickness")
_FLANGED = ("width", "height", "thickness", "flange_thickness")
# Section families make_profile(dims=...) builds, and the dimensions their geometry reads.
REQUIRED_DIMS = {
    "Square Hollow": _HOLLOW,
    "Rectangular Hollow": _HOLLOW,
    "Equal Leg Angles": _HOLLOW,
    "Unequal Leg Angles": _HOLLOW,
    "Flat Sections": ("width", "height"),
    "Square": ("width", "height"),
    "Round Bar": ("height",),
    "Pipe": ("height", "thickness"),
    "Channels": _FLANGED,
    "C": ("width", "height", "thickness", "lip_length"),
    "UPE": _FLANGED,
    "UPN": _FLANGED,
    "HEA": _FLANGED,
    "HEB": _FLANGED,
    "HEM": _FLANGED,
    "IPE": _FLANGED,
    "IPN": _FLANGED,
    **{family: ("width", "height") for family in FIXED_SECTION_FAMILIES},
}

CUSTOM_FAMILY = "Custom Profile"
# Name and label of a new profile, as the Create Profile panel makes them with "Profile_" and the size in the name
# (create_profiles_tool.py, _profile_names): the Name never carries the size, the Label does. FreeCAD numbers the
# next ones (Profile_001, ...).
PROFILE_NAME = "Profile_000"
PROFILE_LABEL = "Profile_{size}000"


def is_container(obj) -> bool:
    """Parts, Bodies and groups: their shape's edge names do not resolve to a child."""
    return hasattr(obj, "hasExtension") and obj.hasExtension("App::GroupExtension")


def is_path_source(obj) -> bool:
    """Whole objects that stand for a path: sketches, 2D objects, parametric lines and bare wires."""
    if is_container(obj):
        return False
    if hasattr(obj, "isDerivedFrom") and obj.isDerivedFrom("Part::Part2DObject"):
        return True
    if isinstance(getattr(obj, "Proxy", None), ParametricLine):
        return True
    shape = getattr(obj, "Shape", None)
    return bool(getattr(shape, "Edges", None)) and not shape.Faces and not shape.Solids


def _place_in(profile, group):
    """Put the profile in ``group``, or the nearest enclosing group that accepts it (a Body rejects profiles)."""
    while group is not None:
        move_profile_to_parent_if_supported(profile, group)
        if profile in group.Group:
            return
        group = nearest_group(group)


def place_beside_source(profile, source) -> None:
    """In place: a profile joins its source's own group, or the nearest enclosing group that accepts it."""
    _place_in(profile, nearest_group(source) if source is not None else None)


def build_profile(
    doc,
    name: str,
    source=None,
    edge: "str | Piece | None" = None,
    *,
    material: str,
    family: str,
    catalog_family: str,
    size: str,
    dims: dict,
    make_fillet: bool,
    anchor: tuple[int, int] = (1, 1),
    rotation: float = 0.0,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    mirror_h: bool = False,
    mirror_v: bool = False,
    pre_extend: bool = False,
    combined_bevel: bool = False,
    length: float = 0.0,
    unit_price: float = 0.0,
    custom_profile=None,
    parent=None,
    bend_k_factor: float = ffu.NOMINAL_K,
):
    """Add one Profile to ``doc``, attached to ``edge`` (such as "Edge3") of ``source``, from validated values.

    ``edge`` may be a Piece of profile_chain.group_edges: the profile is then one bent piece over all its edges. Or one
    of profile_chain.apart: a straight edge or a bend of such a piece on its own, matching the others to weld them.

    ``family`` is the canonical section family and ``catalog_family`` the catalog name it was picked as. ``dims``
    holds every name of DIM_NAMES except "lip_length", which a C section reads when present (mm, kg/m). ``anchor``
    is (x, y) with 0 = left/bottom, 1 = center, 2 = right/top. ``rotation`` is in degrees, offsets and ``length``
    (the length of a profile without a source edge) in mm. ``pre_extend`` extends both ends by the larger of width
    and height, but not those of a closed piece, which meet at its joint. ``parent`` None puts the profile beside its
    source; a given group receives it, or the nearest group holding that one when it rejects profiles (a Body).
    ``bend_k_factor``: as in make_profile. The object is removed again when building fails.
    No transaction, no recompute.
    """
    obj = None
    try:
        obj = doc.addObject("Part::FeaturePython", name)
        obj.addExtension("Part::AttachExtensionPython")

        # Placed before the profile links to anything: a Part receiving it also pulls in what it links to.
        if parent is None:
            place_beside_source(obj, source)
        else:
            _place_in(obj, parent)

        piece = edge if isinstance(edge, Piece) else Piece((edge,))
        link_sub = None
        if source is not None and edge is not None:
            link_sub = (source, list(piece.names))
            obj.MapMode = "NormalToEdge"
            try:
                obj.AttachmentSupport = (source, piece.names[0])
            except AttributeError:  # for Freecad <= 0.21 support
                obj.Support = (source, piece.names[0])

        init_offset = max(dims["width"], dims["height"]) if pre_extend and not piece.closed else 0.0
        obj.MapPathParameter = piece.parameter
        if piece.forward:
            obj.MapReversed = True

        kwargs = {
            "init_mirror_h": mirror_h,
            "init_mirror_v": mirror_v,
            "init_rotation": rotation,
            "init_offset_x": offset_x,
            "init_offset_y": offset_y,
            "init_offset_a": init_offset,
            "init_offset_b": init_offset,
            "catalog_family": catalog_family,
            "init_bend_k_factor": bend_k_factor,
        }
        if custom_profile is not None:
            kwargs["custom_profile"] = custom_profile
        if family == "C" and "lip_length" in dims:
            kwargs["init_lip_length"] = dims["lip_length"]

        if piece.path:
            obj.addProperty(
                "App::PropertyLinkSubGlobal",
                "BendEdge",
                "Bend",
                "Edges, from end A to end B, of the bent path this piece is welded into: it has the section of that path",
            ).BendEdge = (source, list(piece.path))
            obj.setEditorMode("BendEdge", 1)
        if piece.closed:
            # An all-arc ring that is opened at its joint is still a tangent chain: this tells it was one ring.
            obj.addProperty("App::PropertyBool", "ClosedPath", "Bend", "Made over a closed path, with one joint")
            obj.ClosedPath = True
            obj.setEditorMode("ClosedPath", 1)

        Profile(
            obj,
            dims["width"],
            dims["height"],
            dims["thickness"],
            dims["flange_thickness"],
            dims["radius1"],
            dims["radius2"],
            length,
            dims["weight"],
            unit_price,
            make_fillet,
            anchor[0],
            anchor[1],
            material,
            family,
            size,
            combined_bevel,
            link_sub,
            **kwargs,
        )

        if custom_profile is not None:
            # Library sections are shared sources, not children of each profile's Part.
            obj.CustomProfile = custom_profile

        if getattr(obj, "ViewObject", None) is not None:
            if family == CUSTOM_FAMILY:
                ViewProviderCustomProfile(obj.ViewObject)
            else:
                ViewProviderProfile(obj.ViewObject)
        return obj
    except Exception:
        if obj is not None and hasattr(obj, "Name"):
            try:
                doc.removeObject(obj.Name)
            except Exception:
                pass
        raise


def _catalog_dims(size_data) -> dict:
    """Dimensions of a catalog size; a dimension the size does not give is 0.0, as in the task panel."""
    dims = dict.fromkeys(DIM_NAMES, 0.0)
    if isinstance(size_data, dict):
        for key, dim in CATALOG_DIMS.items():
            try:
                dims[dim] = float(size_data[key])
            except (KeyError, TypeError, ValueError):
                pass
    return dims


def _families(catalog, libraries) -> list:
    return sorted({family for library in libraries for family in catalog[library]})


def find_profiles(family: str | None = None, query: str | None = None) -> list[dict]:
    """Catalog sizes, one dict per (library, family, size), in catalog listing order.

    Each entry holds JSON-safe values: "material" (the library name, which make_profile takes as ``material``),
    "family", "canonical_family", "size", "fillet" (the family draws fillets) and "dims", a dict of DIM_NAMES in mm
    ("weight" in kg/m; 0.0 when the size does not give it). ``family`` keeps one catalog family (ValueError naming
    the closest families when no library has it); ``query`` keeps sizes whose size or family name contains it,
    ignoring case.
    """
    catalog = LibraryManager().get_all_profiles()
    if family is not None:
        ffu.check_choice(family, _families(catalog, list(catalog)), "family")
    needle = query.casefold() if query else None
    entries = []
    for material, families in catalog.items():
        for family_name, family_data in families.items():
            if family is not None and family_name != family:
                continue
            for size_name, size_data in family_data.get("sizes", {}).items():
                if needle and needle not in size_name.casefold() and needle not in family_name.casefold():
                    continue
                entries.append(
                    {
                        "material": material,
                        "family": family_name,
                        "canonical_family": get_canonical_family(family_name, family_data),
                        "size": size_name,
                        "fillet": bool(family_data.get("fillet", False)),
                        "dims": _catalog_dims(size_data),
                    }
                )
    return entries


def _catalog_section(catalog, family, size, material):
    """(material, family data, size data) of the first library, in listing order, holding family and size."""
    if material is not None:
        ffu.check_choice(material, list(catalog), "material")
    libraries = list(catalog) if material is None else [material]
    with_family = [library for library in libraries if family in catalog[library]]
    if not with_family:
        ffu.check_choice(family, _families(catalog, libraries), "family")
    if size is None:
        raise ValueError(f"make_profile needs a size of '{family}' (or dims=...).")
    with_size = [library for library in with_family if size in catalog[library][family].get("sizes", {})]
    if not with_size:
        sizes = [name for library in with_family for name in catalog[library][family].get("sizes", {})]
        ffu.check_choice(size, list(dict.fromkeys(sizes)), f"{family} size")
    library = with_size[0]
    family_data = catalog[library][family]
    return library, family_data, family_data["sizes"][size]


def _given_dims(family, dims):
    """Every DIM_NAMES value of ``dims`` as a float; ValueError naming unknown keys or the ones ``family`` needs."""
    ffu.check_choice(family, list(REQUIRED_DIMS), "section family")
    for key in dims:
        ffu.check_choice(key, DIM_NAMES, "dimension")
    missing = [key for key in REQUIRED_DIMS[family] if key not in dims]
    if missing:
        raise ValueError(f"dims of a '{family}' section need: {', '.join(missing)}")
    values = dict.fromkeys(DIM_NAMES, 0.0)
    for key, value in dims.items():
        try:
            values[key] = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"dims['{key}'] must be a number in mm, not {value!r}") from None
    return values


def _anchor_index(value, names, what):
    """Index 0-2 of an alignment given as one of ``names`` or as the int 0, 1 or 2 (not True or 1.0)."""
    if isinstance(value, str):
        return names.index(ffu.check_choice(value, names, what))
    if isinstance(value, int) and not isinstance(value, bool) and value in (0, 1, 2):
        return value
    raise ValueError(f"Unknown {what} {value!r}. Valid: 0, 1, 2, {', '.join(names)}")


def _number(value, what, unit):
    """``value`` as a float; ValueError naming the argument ``what`` otherwise."""
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{what} must be a number in {unit}, not {value!r}") from None


def _edge_references(edges, doc):
    """(object, "EdgeN") pairs, each one checked; an empty name list stands for every edge of a path object."""
    references = []
    for ref, names in edges:
        obj = ffu.resolve_object(ref, doc)
        if is_container(obj):
            raise ValueError(f"{obj.Name} is a container: reference the sketch, wire or line inside it.")
        names = list(names)
        if not names:
            if not is_path_source(obj):
                raise ValueError(f"{obj.Name} is not a path (sketch, wire or line): name its edges, such as 'Edge1'.")
            names = [f"Edge{index + 1}" for index in range(len(obj.Shape.Edges))]
        for name in names:
            name = ffu.check_subelement(obj, name, "Edge")
            if not ffu.is_profile_path(obj.getSubObject(name)):
                raise ValueError(f"{obj.Name} {name} is curved: profiles follow straight edges and circular arcs only.")
            references.append((obj, name))
    if not references:
        raise ValueError("make_profile needs at least one edge, such as [(sketch, ['Edge1'])].")
    return references


def _grouped(references, one_piece):
    """([(source, Piece)], [(source, Split)]) of the checked ``references``, in the order of their first edge.

    Without ``one_piece`` every edge is a Piece of its own, matching those it is welded to. An edge given twice is one
    edge of its bent piece; on a piece of its own it makes a profile each time.
    """
    picked = {}
    for source, name in references:
        picked.setdefault(source, {})[name] = source.getSubObject(name)
    owner, splits = {}, []
    for source, edges in picked.items():
        edges = list(edges.items())
        pieces, split = group_edges(edges)
        if not one_piece:
            pieces, split = apart(edges, pieces), []
        owner.update(((source, name), piece) for piece in pieces for name in piece.names)
        splits.extend((source, item) for item in split)
    grouped = []
    for source, name in references:
        item = (source, owner[source, name])
        if len(item[1].names) == 1 or item not in grouped:
            grouped.append(item)
    return grouped, splits


def _split_warning(source, split):
    x, y, z = (round(value, 3) + 0.0 for value in split.point)
    join = "nearly join" if split.kind == "near" else "meet"
    where = f"at ({x:g}, {y:g}, {z:g}), where {', '.join(split.names)} {join}"
    if split.kind == "fork":
        return f"{source.Label}: a bent piece ends {where}: more than one edge continues it."
    if split.kind == "near":
        return (
            f"{source.Label}: a bent piece ends {where}: to make one piece they must meet within {JOIN_GAP:g} mm and "
            f"be tangent within {math.degrees(JOIN_KINK):g} degrees."
        )
    return f"{source.Label}: a bent piece ends at the sharp corner {where}: the path is separate pieces there."


def make_profile(
    edges: Iterable[tuple[object, Sequence[str]]],
    family: str,
    size: str | None = None,
    *,
    material: str | None = None,
    dims: dict[str, float] | None = None,
    alignment: tuple[str | int, str | int] = ("Center", "Center"),
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    rotation: float = 0.0,
    mirror_h: bool = False,
    mirror_v: bool = False,
    make_fillet: bool | None = None,
    pre_extend: bool = False,
    parent=None,
    doc=None,
    warnings: list | None = None,
    one_piece: bool = True,
    bend_k_factor: float = ffu.NOMINAL_K,
) -> list:
    """Create the Profiles along the referenced edges and return them in input order. Units: mm and degrees.

    Each edge gives one Profile, except that edges of one object joined tangent to each other, one of them an arc at
    least, give one bent piece: one Profile, in the place of its first edge. ``one_piece`` False gives one Profile per
    edge there too (the straights and the bends, to weld): each one has the section the bent piece has there, so they
    match at the joints and their lengths add up to the one of that piece. A bent piece ends at a sharp corner, where
    more than one edge continues it, and where edges nearly meet or are nearly tangent (past profile_chain.JOIN_GAP and JOIN_KINK): each
    such point goes to ``warnings`` when a list is given. A closed path is one piece with its joint in the middle of its
    longest straight edge, or between two arcs without one. A chain of straight edges gives one Profile per edge.

    ``edges`` is a list of ``(obj, ["Edge1", ...])``: ``obj`` is a document object or its Name (looked up in ``doc``,
    by default the active document) and each name a sub-element of its shape such as "Edge3". ``(obj, [])`` stands
    for every edge of a path object (a sketch, wire, Part::Line or parametric line). Each profile goes in the document
    of its source object.

    Section: without ``dims``, ``family`` and ``size`` are catalog names (see find_profiles) and give the dimensions;
    ``material`` is the library name, by default the first library in catalog order holding that family and size.
    With ``dims``, the catalog is not read: ``family`` must be a section family of REQUIRED_DIMS, ``dims`` must hold
    every dimension that family needs (keys of DIM_NAMES: width, height, thickness, flange_thickness, radius1,
    radius2, lip_length in mm, weight in kg/m; the others default to 0.0), and ``size`` (default "") and ``material``
    (default "", else a library name) are free labels stored on the profile. Catalog custom sections ("Custom
    Profile") need the Create Profile panel.

    Placement: ``alignment`` is (x, y) as names ("Left"/"Center"/"Right", "Bottom"/"Center"/"Top") or 0/1/2.
    ``offset_x``/``offset_y`` move the section from the edge in mm, ``rotation`` turns it in degrees, ``mirror_h``/
    ``mirror_v`` flip it. ``make_fillet`` None follows the catalog family (False with ``dims``). ``pre_extend``
    extends both ends by the larger of width and height; the ends of a closed piece meet and are not extended.

    ``bend_k_factor`` is that of the bends of a bent piece, for its length to cut only, never its solid: each one is
    angle (radians) x (K - 0.5) x H longer than the axis through the centroid of the section, H its depth in the plane
    of the bend. 0.5 is that axis; a test bend tells the K of a tube and radius, which may be under 0. On a straight
    profile it changes nothing.

    ``parent`` None puts each profile beside its source, in the source's group or the nearest one accepting it, as
    the Create Profile panel does; a given Part or group receives the profiles. A group rejecting profiles (a Body)
    hands them to the nearest group holding it, and a note goes to ``warnings`` when a list is given.

    In the GUI each profile has the colour the Create Profile panel gives (``profile.PROFILE_COLOR``).

    Every input is checked before anything is created: ValueError naming the valid options (or the closest ones)
    for an unknown family, size, material, object, edge or alignment (a name or the int 0, 1 or 2), or naming the
    argument for a rotation, offset or K-factor that is not a number, and nothing is added. No transaction, no
    recompute.
    """
    if dims is None:
        material, family_data, size_data = _catalog_section(LibraryManager().get_all_profiles(), family, size, material)
        canonical_family = get_canonical_family(family, family_data)
        if canonical_family == CUSTOM_FAMILY:
            raise ValueError(f"'{family}' is a custom section library: create it with the Create Profile panel.")
        section = _catalog_dims(size_data)
        fillet = bool(family_data.get("fillet", False))
    else:
        section = _given_dims(family, dims)
        canonical_family = family
        if material is not None:
            ffu.check_choice(material, list(LibraryManager().get_all_profiles()), "material")
        material = material or ""
        size = size or ""
        fillet = False
    if make_fillet is not None:
        fillet = bool(make_fillet)
    anchor = (_anchor_index(alignment[0], ANCHOR_X, "horizontal alignment"),)
    anchor += (_anchor_index(alignment[1], ANCHOR_Y, "vertical alignment"),)
    rotation = _number(rotation, "rotation", "degrees")
    offset_x, offset_y = _number(offset_x, "offset_x", "mm"), _number(offset_y, "offset_y", "mm")
    try:
        bend_k_factor = float(bend_k_factor)
    except (TypeError, ValueError):
        raise ValueError(f"bend_k_factor must be a number, not {bend_k_factor!r}") from None
    if parent is not None and not is_container(parent):
        raise ValueError(f"parent {getattr(parent, 'Name', parent)!r} is not a Part or group.")
    references = _edge_references(edges, doc if doc is not None else App.ActiveDocument)
    references, splits = _grouped(references, one_piece)

    label = PROFILE_LABEL.format(size=f"{size}_" if size else "")
    created = []
    try:
        for source, edge in references:
            obj = build_profile(
                source.Document,
                PROFILE_NAME,
                source,
                edge,
                material=material,
                family=canonical_family,
                catalog_family=family,
                size=size,
                dims=section,
                make_fillet=fillet,
                anchor=anchor,
                rotation=rotation,
                offset_x=offset_x,
                offset_y=offset_y,
                mirror_h=mirror_h,
                mirror_v=mirror_v,
                pre_extend=pre_extend,
                parent=parent,
                bend_k_factor=bend_k_factor,
            )
            created.append(obj)
            obj.Label = label
            if getattr(obj, "ViewObject", None) is not None:
                # The colour the Create Profile panel gives as it is accepted; without the GUI, restore_view.
                obj.ViewObject.ShapeColor = PROFILE_COLOR
            if parent is not None and obj not in parent.Group and warnings is not None:
                holder = nearest_group(obj)
                warnings.append(
                    f"{parent.Label} ({parent.TypeId}) does not accept profiles: {obj.Label} was placed in "
                    f"{holder.Label if holder is not None else 'the document root'}."
                )
    except Exception:
        for obj in created:
            try:
                obj.Document.removeObject(obj.Name)
            except Exception:
                pass
        raise
    if warnings is not None:
        warnings.extend(_split_warning(*split) for split in splits)
    return created
