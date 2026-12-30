"""MaxProFrame tools for agents: the AGENT_API v1 adapter of MaxFCAgent (its docs/adr/0001-agent-api-v1.md).

Plain data and thin functions that translate JSON params into calls of the headless factories (profile_factory,
the trim factories, create_bom, describe) and add no behaviour of their own. Nothing here imports MaxFCAgent or GUI
code; the factories are imported inside the functions, on the first call, so that discovery stays cheap.

The core validates the params against ``input``, calls ``fn(**params)`` with ``doc=`` and ``warnings=`` when the
function takes them, owns the transaction and recomputes after a mutating tool: nothing here opens a transaction or
recomputes. A ValueError (the agent's invalid_params) names the wrong param and the valid options. Results are dicts;
the core turns the document objects in them into {"name", "label"}. A param the agent leaves out is not passed on:
the factory's own default applies, so the defaults live in the factories only.
"""

import re

AGENT_API = 1
SKILL = "agent/skill.md"

# Alignment names, as profile.ANCHOR_X and ANCHOR_Y give them (tests/test_agent_tools.py keeps them equal).
ALIGN_X = ["Left", "Center", "Right"]
ALIGN_Y = ["Bottom", "Center", "Top"]

# The cells of the sheets make_bom returns that its doc names, by title, as create_bom writes them (the BOM titles are
# in the row above its first piece row, the cut list titles in row 1).
BOM_FIRST_PIECE_ROW = 3
BOM_COLUMNS = {"Length": "E", "Name": "N"}
CUT_LIST_COLUMNS = {"Length": "D", "Quantity": "H"}

_NAME = "Object Name, as the results and describe give it, or its Label (a Label two objects share is refused)."
_REPLACED_SHEET = "Existing sheet whose list is replaced; a new sheet is made instead if the user changed it. "
_SUBS = {"type": ["string", "array"], "items": {"type": "string"}}


def _columns(columns):
    """ "Length in column E, Name in column N" of ``columns``."""
    return ", ".join(f"{title} in column {letter}" for title, letter in columns.items())


def _reference(sub):
    """Schema of a reference {"name", "sub"}, the form describe returns; its "label" is accepted and ignored."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["name"],
        "properties": {
            "name": {"type": "string", "description": _NAME},
            "label": {"type": "string", "description": "Ignored: the name decides."},
            "sub": dict(_SUBS, description=sub),
        },
    }


def _subs(ref, whole):
    """The sub-element names of the reference ``ref`` as the factories take them: ``whole`` when it gives none."""
    sub = ref.get("sub", whole)
    return [sub] if isinstance(sub, str) else sub


def _given(**params):
    """The ``params`` the agent gave: those left out (None) are not passed, so the factory default applies."""
    return {name: value for name, value in params.items() if value is not None}


TOOLS = [
    {
        "id": "find_profiles",
        "doc": "Query the installed profile catalogs, which decide the valid families and sizes. Without family or "
        "query: {families: [{family, sizes (count), materials (libraries)}], total (families)}. With them: "
        "{profiles, total, truncated}, the first limit (default 50) of the total matching sizes, each with material "
        "(the library), family, canonical_family, size, fillet and dims in mm (weight in kg/m). family is an exact "
        "catalog family; query keeps sizes whose size or family name contains it, ignoring case.",
        "input": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "family": {"type": "string", "description": "Exact catalog family; unknown: the closest are named."},
                "query": {"type": "string", "description": "Text the size or family name contains."},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Most sizes returned (default 50); not the family list, which is never cut.",
                },
            },
        },
        "fn": "agent_tools:find_profiles",
        "mutating": False,
        "example": {"family": "Square Hollow", "query": "40x", "limit": 20},
    },
    {
        "id": "make_profile",
        "doc": "Create the Profiles along path edges (sketch, wire, Part::Line or parametric line), in the order "
        "given: one per straight edge or open circular arc, but edges of one path joined tangent, with an arc among "
        "them, make one bent piece (one_piece). Section: catalog family and size from find_profiles (material: the library, default the first one "
        "holding them), or dims in mm with a section family. Units: mm and degrees. Each profile goes beside its "
        "path, or into parent (a Part or group). Returns the profiles; Names follow FreeCAD's numbering "
        "(Profile_000, Profile_001, ...).",
        "input": {
            "type": "object",
            "additionalProperties": False,
            "required": ["edges", "family"],
            "properties": {
                "edges": {
                    "type": "array",
                    "description": "Path edges {name, sub}: straight edges and open circular arcs.",
                    "items": _reference("'Edge1' or a list of them; left out: every edge of the path object."),
                },
                "family": {"type": "string", "description": "Catalog family, or with dims a section family."},
                "size": {"type": "string", "description": "Catalog size such as '40x3.0'; optional with dims."},
                "material": {"type": "string", "description": "Library name (find_profiles 'material')."},
                "dims": {
                    "type": "object",
                    "additionalProperties": {"type": "number"},
                    "description": "Section without the catalog, in mm: width, height, thickness, flange_thickness, "
                    "radius1, radius2, lip_length (weight in kg/m); the family names the ones it needs.",
                },
                "alignment": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["x", "y"],
                    "description": "Where the edge runs through the section; left out: the factory default "
                    "(currently Center, Center).",
                    "properties": {"x": {"type": "string", "enum": ALIGN_X}, "y": {"type": "string", "enum": ALIGN_Y}},
                },
                "offset_x": {"type": "number", "description": "mm"},
                "offset_y": {"type": "number", "description": "mm"},
                "rotation": {"type": "number", "description": "Section rotation, degrees."},
                "mirror_h": {"type": "boolean"},
                "mirror_v": {"type": "boolean"},
                "make_fillet": {"type": ["boolean", "null"], "description": "null: as the catalog family."},
                "pre_extend": {"type": "boolean", "description": "Extend both ends by max(width, height)."},
                "parent": {"type": "string", "description": "Name of the Part or group receiving the profiles."},
                "one_piece": {
                    "type": "boolean",
                    "description": "Tangent straight edges and arcs as one bent tube, else one piece per edge to weld; "
                    "left out: the factory default (currently true). End Miter and Extend / Cut take a bent piece at "
                    "its straight ends, and Extend / Cut goes up to a flat face of one of its straight runs; Notch "
                    "refuses it for now.",
                },
            },
        },
        "fn": "agent_tools:make_profile",
        "example": {"edges": [{"name": "Sketch"}], "family": "Square Hollow", "size": "40x3.0"},
    },
    {
        "id": "end_miter",
        "doc": "Miter the ends of a piece (a profile, or a trim, cutout or hole made from one) against the pieces "
        "it meets: one End Miter per piece, with every piece meeting it as a boundary (at a corner of a frame: the "
        "two neighbours). gap in mm. Returns the End Miter (Name '<piece>_Mt'): later steps use it as the piece.",
        "input": {
            "type": "object",
            "additionalProperties": False,
            "required": ["trimmed_body", "trimming_boundary"],
            "properties": {
                "trimmed_body": {"type": "string", "description": _NAME},
                "trimming_boundary": {
                    "type": "array",
                    "description": "The pieces it is mitered against {name, sub}.",
                    "items": _reference("Left out or '': the whole piece; else a face such as 'Face3' or a list."),
                },
                "extend": {
                    "type": "boolean",
                    "description": "Extend the piece up to the joint; left out: the factory default (currently true).",
                },
                "gap": {"type": "number", "description": "Clearance at the joint, mm."},
            },
        },
        "fn": "agent_tools:end_miter",
        "example": {
            "trimmed_body": "Profile_000",
            "trimming_boundary": [{"name": "Profile_003"}, {"name": "Profile_001"}],
        },
    },
    {
        "id": "notch",
        "doc": "Notch a piece into the whole target profile (a T or cross joint), gap mm all around the target. "
        "Returns the Notch (Name '<piece>_Tr').",
        "input": {
            "type": "object",
            "additionalProperties": False,
            "required": ["body", "target"],
            "properties": {
                "body": {"type": "string", "description": "The piece to notch. " + _NAME},
                "target": {"type": "string", "description": "The profile it goes around. " + _NAME},
                "gap": {"type": "number", "description": "mm"},
            },
        },
        "fn": "agent_tools:notch",
        "example": {"body": "Profile_001", "target": "Profile_000", "gap": 1.0},
    },
    {
        "id": "extend_cut",
        "doc": "Extend or cut a piece up to a face of the target, or to the whole target profile, gap mm short of "
        "it. Pick the face with describe (role 'side'). Returns the Extend Cut (Name '<piece>_Tr').",
        "input": {
            "type": "object",
            "additionalProperties": False,
            "required": ["body", "target"],
            "properties": {
                "body": {"type": "string", "description": "The piece to extend or cut. " + _NAME},
                "target": _reference(
                    "One face such as 'Face3' (or a path 'Part.Face3'); left out: the whole profile. Of a bent "
                    "target, always a flat face of one of its straight runs."
                ),
                "gap": {"type": "number", "description": "mm"},
            },
        },
        "fn": "agent_tools:extend_cut",
        "example": {"body": "Profile_000", "target": {"name": "Profile_001", "sub": "Face3"}},
    },
    {
        "id": "make_bom",
        "doc": "Write the BOM spreadsheet of pieces, links, groups, Parts or fusions, and their cut list when "
        "cut_list: the last piece of each chain (the End Miter, not its profile), or the group holding them. "
        "Lengths in mm, angles in degrees. Returns the sheets and their rows as written: bom_rows[0] is row 1, "
        f"bom_rows[i][0] column A (BOM piece rows from row {BOM_FIRST_PIECE_ROW}: {_columns(BOM_COLUMNS)}; cut list "
        f"rows: {_columns(CUT_LIST_COLUMNS)}). With a bent piece, both have one more column at the end, Bends (O in "
        "the BOM, I in the cut list): 'R100.0 90.0° / R200.0 45.0°' is the radius on the neutral axis, mm, and the "
        "angle of each bend from end A. Length cells are plain numbers ('640.0'); text cells such as the "
        "angles and the cut list titles use the decimal separator of FreeCAD's language ('45,0' in Spanish).",
        "input": {
            "type": "object",
            "additionalProperties": False,
            "required": ["objects"],
            "properties": {
                "objects": {"type": "array", "items": {"type": "string"}, "description": "Names or Labels."},
                "name": {"type": "string", "description": "BOM sheet name; cut list: '<name>_CutList'."},
                "full_parent_path": {"type": "boolean"},
                "include_links": {"type": "boolean"},
                "group": {"type": "boolean", "description": "One row per identical piece or link."},
                "cut_list": {"type": "boolean"},
                "stock_length": {
                    "type": "number",
                    "description": "Bar length, mm; left out: the factory default (currently 6000 mm).",
                },
                "kerf": {
                    "type": "number",
                    "description": "Saw cut, mm; left out: the factory default (currently 1 mm).",
                },
                "bom_spreadsheet": {"type": "string", "description": _REPLACED_SHEET + _NAME},
                "cutlist_spreadsheet": {"type": "string", "description": _REPLACED_SHEET + _NAME},
            },
        },
        "fn": "agent_tools:make_bom",
        "example": {"objects": ["Profile_000_Mt", "Profile_001_Mt"], "cut_list": True},
    },
]


def find_profiles(family=None, query=None, limit=50):
    from freecad.maxproframe.profile_factory import find_profiles as find

    entries = find(family, query)
    if family is None and not query:
        families = {}
        for entry in entries:
            item = families.setdefault(entry["family"], {"family": entry["family"], "sizes": 0, "materials": []})
            item["sizes"] += 1
            if entry["material"] not in item["materials"]:
                item["materials"].append(entry["material"])
        return {"families": list(families.values()), "total": len(families)}
    return {"profiles": entries[:limit], "total": len(entries), "truncated": len(entries) > limit}


def make_profile(
    edges,
    family,
    size=None,
    material=None,
    dims=None,
    alignment=None,
    offset_x=None,
    offset_y=None,
    rotation=None,
    mirror_h=None,
    mirror_v=None,
    make_fillet=None,
    pre_extend=None,
    parent=None,
    one_piece=None,
    doc=None,
    warnings=None,
):
    from freecad.maxproframe import profile_factory
    from freecad.maxproframe._utils import resolve_object

    # make_fillet null ("as the catalog family") is the factory default: left out as well.
    options = _given(
        size=size,
        material=material,
        dims=dims,
        offset_x=offset_x,
        offset_y=offset_y,
        rotation=rotation,
        mirror_h=mirror_h,
        mirror_v=mirror_v,
        make_fillet=make_fillet,
        pre_extend=pre_extend,
        one_piece=one_piece,
    )
    if alignment is not None:
        options["alignment"] = (alignment["x"], alignment["y"])
    if parent is not None:
        options["parent"] = resolve_object(parent, doc)
    # No sub: [], which make_profile takes for every edge of the path object.
    edges = [(edge["name"], _subs(edge, [])) for edge in edges]
    return {"profiles": profile_factory.make_profile(edges, family, doc=doc, warnings=warnings, **options)}


def end_miter(trimmed_body, trimming_boundary, extend=None, gap=None, doc=None):
    from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile

    # No sub: "", which make_end_miter_profile takes (and TrimmingBoundary keeps) for the whole piece.
    boundaries = [(ref["name"], ref.get("sub", "")) for ref in trimming_boundary]
    options = _given(extend=extend, gap=gap)
    return {"miter": make_end_miter_profile(trimmed_body, boundaries, doc=doc, **options)}


def notch(body, target, gap=None, doc=None):
    from freecad.maxproframe.create_notch_tool import make_notch_profile

    return {"notch": make_notch_profile(body, target, doc=doc, **_given(gap=gap))}


def extend_cut(body, target, gap=None, doc=None):
    from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile

    # No sub: (), which make_target_joint takes for the whole profile.
    target = (target["name"], _subs(target, ()))
    return {"extend_cut": make_extend_cut_profile(body, target, doc=doc, **_given(gap=gap))}


def make_bom(
    objects,
    name=None,
    full_parent_path=None,
    include_links=None,
    group=None,
    cut_list=None,
    stock_length=None,
    kerf=None,
    bom_spreadsheet=None,
    cutlist_spreadsheet=None,
    doc=None,
):
    from freecad.maxproframe.create_bom import make_bom_from_objects

    options = _given(
        name=name,
        full_parent_path=full_parent_path,
        include_links=include_links,
        group=group,
        cut_list=cut_list,
        stock_length=stock_length,
        kerf=kerf,
        bom_spreadsheet=bom_spreadsheet,
        cutlist_spreadsheet=cutlist_spreadsheet,
    )
    bom, cuts = make_bom_from_objects(objects, doc=doc, **options)
    return {
        "bom": bom,
        "bom_rows": _rows(bom),
        "cut_list": cuts,
        "cut_list_rows": None if cuts is None else _rows(cuts),
    }


def _rows(sheet):
    """The text of each cell of ``sheet`` as written (without the quote that keeps it text): the cell of row r and
    column c (A = 1) is rows[r - 1][c - 1], so A1 is rows[0][0]."""
    rows = []
    for address in sheet.getNonEmptyCells():
        letters, number = re.fullmatch(r"([A-Z]+)([0-9]+)", address).groups()
        column = 0
        for letter in letters:
            column = column * 26 + ord(letter) - ord("A") + 1
        rows.extend([] for _ in range(int(number) - len(rows)))
        row = rows[int(number) - 1]
        row.extend("" for _ in range(column - len(row)))
        row[column - 1] = sheet.getContents(address).removeprefix("'")
    return rows


def describe(obj, sub=None, *, doc=None):
    """``describe.describe``, the adapter's describe hook: the core's describe tool calls it for MaxProFrame objects."""
    from freecad.maxproframe.describe import describe as frame_describe

    return frame_describe(obj, sub, doc=doc)
