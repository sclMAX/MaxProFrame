---
title: Profiles — data model
owner: sclMAX
sources:
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/profile_factory.py
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/edit_profile_tool.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/c_profile.py
  - freecad/maxproframe/create_link.py
verified: 5027b899
status: current
---

# Profiles — data model

A profile lives in the `.FCStd` document as one `Part::FeaturePython` object with the `Part::AttachExtensionPython` extension and a `Profile` proxy (`profile_factory.py:build_profile`). The feature has no database: what is persisted is the object's properties, its links, and the proxy state that FreeCAD saves with the document.

The property tables below are hand-built from the `addProperty` calls in `profile.py:Profile.__init__`, `Profile.set_properties`, `Profile.run_compatibility_migrations`, `Profile.onDocumentRestored`, `profile.py:_set_bend`, `profile.py:_set_roll`, `profile_factory.py:build_profile` and `_utils.py:add_custom_profile_link`. A generator does not exist for them (decision S6 of the docs plan).

```mermaid
erDiagram
    PROFILE }o--o| PATH_SOURCE : "Target (one edge, or the edges of a bent piece)"
    PROFILE }o--o| SECTION_SKETCH : "CustomProfile (global link)"
    APP_PART |o--o{ PROFILE : "Group, when Create a Part"
    APP_PART |o--o{ PATH_SOURCE : "Group, the sketch or its Body"
    CATALOG_SIZE ||--o{ PROFILE : "copied by value: Material, CatalogFamily, SizeName"
    ATTACHED_LINK }o--|| PROFILE : "LinkedObject"
    PROFILE {
        string Name "permanent, never holds the size"
        string Label "naming options, follows the size"
        string Family "geometry family"
        string CatalogFamily "catalog variant"
        float ProfileLength "path length plus OffsetA and OffsetB"
        list BendRadii "bent over several edges only"
        enum AnchorX "Left Center Right"
        enum AnchorY "Bottom Center Top"
    }
    PATH_SOURCE {
        string kind "sketch, 2D object, ParametricLine, wire, or edge of a solid"
        string edge "EdgeN"
    }
    SECTION_SKETCH {
        string FF_AssetPath "library provenance"
        string FF_AssetId "library provenance"
    }
    CATALOG_SIZE {
        string material "library feature"
        string family "library feature"
        string size "library feature"
    }
```

Notes on the relations:

- **PATH_SOURCE.** `Target` is an `App::PropertyLinkSubGlobal` `(feature, edges)`, added only when the profile has a path (`Profile.__init__`, `if link_sub`). It names one edge, or all the edges of a [bent piece](README.md#bent-pieces) in order from end A to end B. The first edge also goes to `AttachmentSupport` (or `Support` on FreeCAD ≤ 0.21) with `MapMode = "NormalToEdge"` (`profile_factory.py:build_profile`; see [Attachment](#attachment-and-expressions-set-by-build_profile-or-the-proxy)). A free-standing profile (manual length) has no `Target` property at all. A path is a sketch, a `Part::Part2DObject`, a `ParametricLine`, a wire-only shape, or an edge picked on a solid. Parts, Bodies, groups and solids picked whole give no edges (`profile_factory.py:is_path_source`, `create_profiles_tool.py:CreateProfileTaskPanel._selection_edges`). Only straight edges and open circular arcs count (`_utils.py:is_profile_path`).
- **SECTION_SKETCH.** Only for `Family == "Custom Profile"`. It is a sketch imported from a folder library by `section_library.get_or_import_section_sketch`, and is shared by every profile of that size. It is not a child of the profile's Part ("Library sections are shared sources", `profile_factory.py:build_profile`). The `FF_*` provenance properties belong to the [libraries feature](../libraries/README.md).
- **APP_PART.** With "Create a Part", the panel moves the path (or the PartDesign Body that owns it) and the profiles into one `App::Part` per session. It reuses a Part that already holds the path (`_part_for_source`, `_part_member`). With "In place", a profile joins the nearest folder or Part of its path. A Body rejects it, so it climbs to the next group or stays at the document root (`profile_factory.py:place_beside_source`, `ff_tools.py:move_profile_to_parent_if_supported`).
- **CATALOG_SIZE.** Catalog values are copied into the profile when it is created or edited. The profile keeps no link to the catalog, so later library changes do not reach existing profiles (`BaseProfileTaskPanel.update_profile`, `Profile.set_properties`).
  > Inferred: catalog values are a snapshot on purpose, so a document opens without its library. This is supported by `EditProfileTaskPanel.initialize_ui`, which adds the saved material, family and size to the combos when the catalog lacks them.
- **ATTACHED_LINK.** `MaxProFrame_Link` creates an `App::Link` with attachment, `PID` and `MaxProFrameVersion` pointing at the root object of the selection (`create_link.py:makeLink`, `add_link`).

## Data dictionary

The *Units* column states what the code says. The `App::PropertyFloat` dimensions carry no FreeCAD unit. The convention is "lengths in mm, angles in degrees, linear weights in kg/m" (`profile_factory.py`, module docstring).

Writers named below:

- **build**: `profile_factory.py:build_profile`, called by the Create panel and by `make_profile`.
- **init**: `Profile.__init__`, called once from `build_profile`.
- **set**: `Profile.set_properties`, called from `BaseProfileTaskPanel.update_profile` by both panels. It skips a property driven by an expression (`assign`).
- **exec**: `Profile.execute`.
- **user**: the FreeCAD property editor.

### Group "Profile"

| Profile.field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| PID | PropertyString | Piece ID for cut lists | free text, `""` at creation | — | init; `populate_ids.py` ([output](../output/README.md)) |
| MaxProFrameVersion | PropertyString | Workbench version that created the object | `version.py:__version__` | — | init |
| Material | PropertyString | Catalog material (library name) | catalog keys, or any saved text | — | init, set |
| Family | PropertyString | Geometry family that `execute` draws | see [Families](#families); `"Custom Profile"` when a section sketch is given | — | init, set |
| CatalogFamily | PropertyString | Catalog family variant chosen in the combo (may differ from `Family`, see `library_manager.get_canonical_family`) | catalog family keys | — | init, set (added by set if missing) |
| CustomProfile | PropertyLinkGlobal | Section sketch of a custom profile; editable on profiles | a sketch or `None` | — | init (`add_custom_profile_link`), build, `update_profile`; `restore_custom_profile_link` turns an old local link into a global one |
| SizeName | PropertyString | Catalog size (or custom profile code) | catalog size keys | — | init, set |
| ProfileHeight | PropertyFloat | Section height; the diameter for Round Bar and Pipe | > 0 | mm | init, set; exec for Custom Profile (section bounding box) |
| ProfileWidth | PropertyFloat | Section width; ignored for Round Bar and Pipe (height is used) | > 0 | mm | init, set; exec for Custom Profile |
| ProfileLength | PropertyFloat | Manual length; with a path, `execute` overwrites it with edge length + `OffsetA` + `OffsetB`. On a bent profile it is the developed length: every straight and every bend on the neutral axis with what `BendKFactor` adds, offsets included, bevels not | ≥ 0 | mm | init, set, exec |
| Thickness | PropertyFloat | "Thickness of all the profile or the web" | > 0 for C (`validate_c_dimensions`) | mm | init, set |
| ThicknessFlange | PropertyFloat | "Thickness of the flanges" | — | mm | init, set |
| RadiusLarge | PropertyFloat | "Large radius" | angles with fillet: > 0, `R + r ≤ min(W, H) − Thickness` ([angle fillet validation](../../angle-fillet-validation.md)) | mm | init, set |
| RadiusSmall | PropertyFloat | "Small radius" | angles with fillet: 0 < r ≤ Thickness | mm | init, set; exec sets `RadiusLarge − Thickness` for a filleted C |
| MakeFillet | PropertyBool | "Whether to draw the fillets or not" | true, false | — | init, set |
| LipLength | PropertyFloat | "Lip length for C profiles"; only exists when `Family == "C"` | `validate_c_dimensions` rules | mm | init, set; migration adds it with 0.0 |
| BevelACutY, BevelACutX, BevelBCutY, BevelBCutX | PropertyFloat | Start (A) and end (B) bevel on the first axis (Y) and rotated cut on the second axis (X); only when not `bevels_combined`. On a bent profile they need a straight run at that end, at least as long as the cut (`Profile._beveled_ends`) | clamped to [−60, 60] by `execute` | degrees (`profile.py:bevel_turns`) | init (0), user; exec clamps |
| BevelStartCut, BevelStartRotate, BevelEndCut, BevelEndRotate | PropertyFloat | Combined-bevel variant, only when `bevels_combined`; code comment "TODO NOT USED" | clamped to [−60, 60] | degrees (`profile.py:bevel_turns`) | init (0), user; exec clamps |
| OffsetA, OffsetB | PropertyFloat | Extension of the start (A) and end (B) beyond the path edge; "pre-extend" sets both to `max(width, height)`, or to 0 on a closed bent piece, whose ends meet. On a bent profile they are measured on the neutral axis, along the arc when the end is a bend | any on a straight profile; a bent one refuses those that leave nothing of an end, more than a full turn, or an overlap at a closed joint | mm | init; `CreateProfileTaskPanel.update_profile`; user, and [cuts](../cuts/README.md) |
| AnchorX | PropertyEnumeration | Path alignment, horizontal | `Left`, `Center`, `Right` (`ANCHOR_X`) | — | init, set |
| AnchorY | PropertyEnumeration | Path alignment, vertical | `Bottom`, `Center`, `Top` (`ANCHOR_Y`) | — | init, set |
| MirrorH | PropertyBool | Mirror the section horizontally (flip X) about its bounding-box centre | true, false | — | init, set |
| MirrorV | PropertyBool | Mirror the section vertically (flip Y) | true, false | — | init, set |
| RotationAngle | PropertyFloat | Section rotation around the path axis; drives `AttachmentOffset.Rotation.Angle` by expression. On a bent profile it starts from the bending plane (`BendRoll`) | any; the panel offers 0, 90, 180, 270 | degrees | init, set |
| OffsetX | PropertyDistance | Displacement from the path edge in the sketch plane; drives `AttachmentOffset.Base.x` | any | length (mm) | init, set |
| OffsetY | PropertyDistance | Displacement along the sketch normal; drives `AttachmentOffset.Base.y` | any | length (mm) | init, set |

### Group "Base"

| Profile.field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| Target | PropertyLinkSubGlobal | Path edges `(feature, ("EdgeN", …))`, from end A to end B on a bent piece; global so the profile may sit outside the sketch's Body | only on path profiles; several edges must be one tangent chain | — | init |
| LinearWeight | PropertyFloat | "Linear weight in kg/m" | ≥ 0 | kg/m | init, set |
| ApproxWeight | PropertyFloat | `LinearWeight * L / 1000`, with `L` the length `ProfileLength` holds on a path profile, or that plus both offsets on a free-standing one; read-only in the editor | — | kg | init, exec |
| UnitPrice | PropertyFloat | Price per metre ("Approximate linear price") | ≥ 0 | currency per metre; currency TBD (owner: sclMAX) | init, set |
| Price | PropertyFloat | `UnitPrice * L / 1000`; read-only | — | currency TBD (owner: sclMAX) | init, exec |

### Group "Structure" (all read-only in the editor)

| Profile.field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| Width | PropertyLength | Copy of `ProfileWidth` for downstream pieces | — | length (mm) | init, exec (`_update_structure_data`) |
| Height | PropertyLength | Copy of `ProfileHeight` | — | length (mm) | init, exec |
| Length | PropertyLength | Length to cut the piece, see [Length](#length) | — | length (mm) | init, exec; `restore_length` on open |
| Cutout | PropertyBool | "Has Cutout"; always `False` on a profile (cutout pieces set their own) | false | — | init |
| CuttingAngleA, CuttingAngleB | PropertyString | Readable cut angle of end A and of end B, see [Cutting angles](#cutting-angles) | e.g. `"0.0"`, `"45.0"`, `"* 30.0"`, `"10.0 / 20.0"`, `"N/A"` | degrees as text | exec |

### Group "Bend"

Only bent profiles, and the pieces made to be welded into a bent path, have these, except `BendKFactor`, which every profile has. All but that one are read-only in the editor. `execute` adds and removes the first five, so a profile that becomes straight loses them (`profile.py:BEND_PROPERTIES`, `_set_bend`, `_set_roll`).

| Profile.field | Type | Meaning | On which profile | Units | Written by |
|---|---|---|---|---|---|
| BendKFactor | PropertyFloat, editable | Correction of the length to cut: each bend counts angle x (K - 0.5) x H more, H the depth of the section in its plane (`profile_chain.py:Run.cut_gain`). 0.5: the axis through the centroid | every profile; of use on a bent one, and kept while it is straight | — | init (`make_profile(bend_k_factor=)`, 0.5 by default); both profile panels; user; the restore migration (0.5) |
| BendRadius | PropertyLength | Radius of the bend, on the neutral axis | on one arc | length (mm) | exec |
| BendAngle | PropertyAngle | Angle of the bend, `OffsetA` and `OffsetB` included | on one arc | degrees | exec |
| BendRadii | PropertyFloatList | Radius of each bend from end A to end B, on the neutral axis. Consecutive arcs with the same radius (0.05 mm), axis (0.05 degrees) and sense are one bend (`profile_chain.py:Run.goes_on`) | over several edges | mm | exec |
| BendAngles | PropertyFloatList | Angle of each bend, in the same order; an offset counts in a bend at that end | over several edges | degrees | exec |
| BendRoll | PropertyFloat | Turn of the section from the upright position of a straight profile to its bending plane | bent, or welded next to a bend; absent when it is 0 | degrees | exec |
| BendEdge | PropertyLinkSubGlobal | Edges, from end A to end B, of the bent path this piece is welded into | made with **One piece per edge** from a tangent chain with an arc | — | build; exec removes it when the edge is not one of that path any more |
| ClosedPath | PropertyBool | The piece was made over a closed path, with one joint. `execute` refuses it once the path is open | closed bent pieces | — | build |

### Length

`Length` is what the shop measures to cut the piece ([ADR 0006](../../adr/0006-piece-length-is-the-tape-length.md); [ADR 0009](../../adr/0009-bent-piece-length-is-its-developed-length.md) for bent pieces). `_utils.py:length_along_normal` gives it, except for a bent piece with bevels:

| Profile | `Length` |
|---|---|
| Straight, with a straight side outside | Longest straight side along the path direction (`_utils.py:longest_side`) |
| Straight, with a round or curved outside | Tip to tip along the path direction. That is `Pipe`, `Round Bar` and a custom section whose outline has no straight side: a circle, an ellipse, or splines without a straight stretch (`_utils.py:_is_round`, `_tip_to_tip`) |
| On one arc | Developed length, `BendRadius` × `BendAngle` in radians, with what `BendKFactor` adds |
| Over several edges, square ends | Developed length, `ProfileLength` |
| Over several edges, with a bevel | Longest side of the straight bar with its bevels, before it is bent; tip to tip for a section without corners (`Profile._bent_shape`, `taped`). `ProfileLength` stays the developed length |
| Without a path | `ProfileLength`, see [finding 12](states.md#findings) |

### Cutting angles

`CuttingAngleA` is the angle at end A and `CuttingAngleB` the one at end B. On a profile they come from its own bevels only (`_utils.py:get_readable_cutting_angles`):

- No bevel gives `"0.0"`. Bevels on one same axis give one angle per end, without sign unless the two ends have opposite signs.
- One bevel per end on different axes gives `"* "` before the angle of end B.
- Any other mix gives both axes of each end, `"Y / X"`.
- A profile with combined bevels has no `BevelACutY` and gives `"N/A"`.

A trim or a cutout has its own pair, which tells the cut of each end: see [cut angles](../cuts/data.md#cut-angles).

### Attachment and expressions (set by `build_profile` or the proxy)

| Profile.field | Value | Set by |
|---|---|---|
| MapMode | `"NormalToEdge"` on path profiles | `build_profile` |
| AttachmentSupport (`Support` on FreeCAD ≤ 0.21) | `(feature, edge)`, the first edge of the path | `build_profile` |
| MapPathParameter | `1`: end A is the last end of the edge. `0` when the first edge is followed in its own sense, `0.5` when a closed piece has its joint in the middle of that edge (`profile_chain.py:Piece.parameter`) | `build_profile` |
| MapReversed | `True` when the first edge is followed in its own sense (`Piece.forward`) | `build_profile` |
| AttachmentOffset.Rotation.Angle | expression `RotationAngle`; `RotationAngle + BendRoll` when there is a roll | `Profile.__init__`; exec (`profile.py:_attachment_expressions`) |
| AttachmentOffset.Base.x / .y | expressions `OffsetX` / `OffsetY`; the same displacement turned by `BendRoll` when there is a roll | `Profile.__init__`; exec (`profile.py:_attachment_expressions`) |

`execute` leaves an `AttachmentOffset` driven by other expressions as it is, and prints a warning when the section is then off its bending plane (`profile.py:bending_roll`).

Expressions the user sets on a field in the Edit panel bind straight to the property (`edit_profile_tool.py:BOUND_FIELDS`). A catalog size change in Edit clears the expressions of the section fields (`CATALOG_SECTION`) before refilling them (`EditProfileTaskPanel.on_size_changed`).

### Proxy state

`Profile` sets `self.Type = "Profile"` and `self.bevels_combined` and defines no `dumps`/`loads`.

> Inferred: FreeCAD saves those two attributes with the proxy by its default serialization. `execute` reads `self.bevels_combined` to choose the bevel properties.

## Families

The `Family` values `Profile.execute` draws are:

- **Angles:** `Equal Leg Angles`, `Unequal Leg Angles`.
- **Flats and squares:** `Flat Sections`, `Square`, `Square Hollow`, `Rectangular Hollow`.
- **Channels:** `Channels`, `C`, `UPE`, `UPN`.
- **Beams:** `IPE`, `IPN`, `HEA`, `HEB`, `HEM`.
- **Round:** `Round Bar`, `Pipe`.
- **Custom:** `Custom Profile`.
- **Aluminium extrusions:** `V-Slot`, `T-Slot`, `T-Slot 3-Slots`, `T-Slot 2-Slots`, `T-Slot 2-Slots Opp`, `T-Slot 1-Slot`.

The aluminium extrusions are in `FIXED_SECTION_FAMILIES`: only 20×20 (V-Slot also 20×40, 20×60, 20×80) exist, and any other size raises `ValueError`. `FLANGE_ANGLES` holds a flange slope in degrees per family. `execute` reads it only for the tapered flanges of `UPN` (4.57) and `IPN` (8). The other families draw parallel flanges (`Yd = 0`), so their entries are never read.

## Money rules

`Price` and `ApproxWeight` are plain floats computed in `Profile.execute`. No rounding is applied there, and no currency is stored. Rounding and currency for reports belong to [output](../output/README.md). Currency: TBD (owner: sclMAX).

## Retention

Profiles live as long as the document. No separate retention applies.

## Open questions

- Should the `App::PropertyFloat` dimensions (mm by the convention of `profile_factory.py`) become `App::PropertyLength`? TBD (owner: sclMAX)
- Currency of `UnitPrice` and `Price`. TBD (owner: sclMAX)
- Is ±60 degrees the intended limit of a bevel? `profile.py:bevel_turns` states the clamp, but nothing gives its reason. TBD (owner: sclMAX)

See also: [README](README.md) · [States](states.md) · [Flows](flows.md) · [Glossary](../../glossary.md)
