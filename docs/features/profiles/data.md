---
title: Profiles — data model
owner: sclMAX
sources:
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/edit_profile_tool.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/c_profile.py
  - freecad/maxproframe/create_link.py
verified: 0e7f30c
status: current
---

# Profiles — data model

A profile lives in the `.FCStd` document as one `Part::FeaturePython` object with the `Part::AttachExtensionPython` extension and a `Profile` proxy (`create_profiles_tool.py:CreateProfileTaskPanel.make_profile`). The feature has no database: what is persisted is the object's properties, its links, and the proxy state that FreeCAD saves with the document.

The property tables below are hand-built from the `addProperty` calls in `profile.py:Profile.__init__`, `Profile.set_properties`, `Profile.run_compatibility_migrations`, `Profile.onDocumentRestored` and `_utils.py:add_custom_profile_link`. A generator does not exist for them (decision S6 of the docs plan).

```mermaid
erDiagram
    PROFILE }o--o| PATH_SOURCE : "Target and AttachmentSupport (one edge)"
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

- **PATH_SOURCE.** `Target` is an `App::PropertyLinkSubGlobal` `(feature, edge)`, added only when the profile has a path (`Profile.__init__`, `if link_sub`). The same pair goes to `AttachmentSupport` (or `Support` on FreeCAD ≤ 0.21) with `MapMode = "NormalToEdge"` and `MapPathParameter = 1` (`make_profile`). A free-standing profile (manual length) has no `Target` property at all. A path is a sketch, a `Part::Part2DObject`, a `ParametricLine`, a wire-only shape, or an edge picked on a solid. Parts, Bodies, groups and solids picked whole give no edges (`create_profiles_tool.py:_is_path_source`, `_selection_edges`).
- **SECTION_SKETCH.** Only for `Family == "Custom Profile"`. It is a sketch imported from a folder library by `section_library.get_or_import_section_sketch`, and is shared by every profile of that size. It is not a child of the profile's Part ("Library sections are shared sources", `make_profile`). The `FF_*` provenance properties belong to the [libraries feature](../libraries/README.md).
- **APP_PART.** With "Create a Part", the panel moves the path (or the PartDesign Body that owns it) and the profiles into one `App::Part` per session. It reuses a Part that already holds the path (`_part_for_source`, `_part_member`). With "In place", a profile joins the nearest folder or Part of its path. A Body rejects it, so it climbs to the next group or stays at the document root (`_place_beside_source`, `ff_tools.py:move_profile_to_parent_if_supported`).
- **CATALOG_SIZE.** Catalog values are copied into the profile when it is created or edited. The profile keeps no link to the catalog, so later library changes do not reach existing profiles (`BaseProfileTaskPanel.update_profile`, `Profile.set_properties`).
  > Inferred: catalog values are a snapshot on purpose, so a document opens without its library. This is supported by `EditProfileTaskPanel.initialize_ui`, which adds the saved material, family and size to the combos when the catalog lacks them.
- **ATTACHED_LINK.** `MaxProFrame_Link` creates an `App::Link` with attachment, `PID` and `MaxProFrameVersion` pointing at the root object of the selection (`create_link.py:makeLink`, `add_link`).

## Data dictionary

The *Units* column states what the code says. The `App::PropertyFloat` dimensions carry no FreeCAD unit. Millimetres are inferred from `ApproxWeight = LinearWeight * L / 1000` with `LinearWeight` in kg/m (`Profile.__init__`, `Profile.execute`).

Writers named below:

- **init**: `Profile.__init__`, called once from `make_profile`.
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
| CustomProfile | PropertyLinkGlobal | Section sketch of a custom profile; editable on profiles | a sketch or `None` | — | init (`add_custom_profile_link`), `make_profile`, `update_profile`; `restore_custom_profile_link` turns an old local link into a global one |
| SizeName | PropertyString | Catalog size (or custom profile code) | catalog size keys | — | init, set |
| ProfileHeight | PropertyFloat | Section height; the diameter for Round Bar and Pipe | > 0 | mm (inferred) | init, set; exec for Custom Profile (section bounding box) |
| ProfileWidth | PropertyFloat | Section width; ignored for Round Bar and Pipe (height is used) | > 0 | mm (inferred) | init, set; exec for Custom Profile |
| ProfileLength | PropertyFloat | Manual length; with a path, `execute` overwrites it with edge length + `OffsetA` + `OffsetB` | ≥ 0 | mm (inferred) | init, set, exec |
| Thickness | PropertyFloat | "Thickness of all the profile or the web" | > 0 for C (`validate_c_dimensions`) | mm (inferred) | init, set |
| ThicknessFlange | PropertyFloat | "Thickness of the flanges" | — | mm (inferred) | init, set |
| RadiusLarge | PropertyFloat | "Large radius" | angles with fillet: > 0, `R + r ≤ min(W, H) − Thickness` ([angle fillet validation](../../angle-fillet-validation.md)) | mm (inferred) | init, set |
| RadiusSmall | PropertyFloat | "Small radius" | angles with fillet: 0 < r ≤ Thickness | mm (inferred) | init, set; exec sets `RadiusLarge − Thickness` for a filleted C |
| MakeFillet | PropertyBool | "Whether to draw the fillets or not" | true, false | — | init, set |
| LipLength | PropertyFloat | "Lip length for C profiles"; only exists when `Family == "C"` | `validate_c_dimensions` rules | mm (inferred) | init, set; migration adds it with 0.0 |
| BevelACutY, BevelACutX, BevelBCutY, BevelBCutX | PropertyFloat | Start (A) and end (B) bevel on the first axis (Y) and rotated cut on the second axis (X); only when not `bevels_combined` | clamped to [−60, 60] by `execute` | degrees (inferred from `Part.Shape.rotate`) | init (0), user; exec clamps |
| BevelStartCut, BevelStartRotate, BevelEndCut, BevelEndRotate | PropertyFloat | Combined-bevel variant, only when `bevels_combined`; code comment "TODO NOT USED" | clamped to [−60, 60] | degrees (inferred) | init (0), user; exec clamps |
| OffsetA, OffsetB | PropertyFloat | Extension of the start (A) and end (B) beyond the path edge; "pre-extend" sets both to `max(width, height)` | any | mm (inferred) | init; `CreateProfileTaskPanel.update_profile`; user, and [cuts](../cuts/README.md) |
| AnchorX | PropertyEnumeration | Path alignment, horizontal | `Left`, `Center`, `Right` (`ANCHOR_X`) | — | init, set |
| AnchorY | PropertyEnumeration | Path alignment, vertical | `Bottom`, `Center`, `Top` (`ANCHOR_Y`) | — | init, set |
| MirrorH | PropertyBool | Mirror the section horizontally (flip X) about its bounding-box centre | true, false | — | init, set |
| MirrorV | PropertyBool | Mirror the section vertically (flip Y) | true, false | — | init, set |
| RotationAngle | PropertyFloat | Section rotation around the path axis; drives `AttachmentOffset.Rotation.Angle` by expression | any; the panel offers 0, 90, 180, 270 | degrees | init, set |
| OffsetX | PropertyDistance | Displacement from the path edge in the sketch plane; drives `AttachmentOffset.Base.x` | any | length (mm) | init, set |
| OffsetY | PropertyDistance | Displacement along the sketch normal; drives `AttachmentOffset.Base.y` | any | length (mm) | init, set |

### Group "Base"

| Profile.field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| Target | PropertyLinkSubGlobal | Path edge `(feature, ("EdgeN",))`; global so the profile may sit outside the sketch's Body | only on path profiles | — | init |
| LinearWeight | PropertyFloat | "Linear weight in kg/m" | ≥ 0 | kg/m | init, set |
| ApproxWeight | PropertyFloat | `LinearWeight * L / 1000`; read-only in the editor | — | kg | init, exec |
| UnitPrice | PropertyFloat | Price per metre ("Approximate linear price") | ≥ 0 | currency per metre; currency TBD (owner: sclMAX) | init, set |
| Price | PropertyFloat | `UnitPrice * L / 1000`; read-only | — | currency TBD (owner: sclMAX) | init, exec |

### Group "Structure" (all read-only in the editor)

| Profile.field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| Width | PropertyLength | Copy of `ProfileWidth` for downstream pieces | — | length (mm) | init, exec (`_update_structure_data`) |
| Height | PropertyLength | Copy of `ProfileHeight` | — | length (mm) | init, exec |
| Length | PropertyLength | Tape length: longest straight side along the path direction (`_utils.length_along_normal`), or `ProfileLength` without a path | — | length (mm) | init, exec; `restore_length` on open |
| Cutout | PropertyBool | "Has Cutout"; always `False` on a profile (cutout pieces set their own) | false | — | init |
| CuttingAngleA, CuttingAngleB | PropertyString | Readable cut angles from the four bevels (`_utils.get_readable_cutting_angles`) | e.g. `"0.0"`, `"45.0"`, `"N/A"` | degrees as text | exec |

### Attachment and expressions (set by the panel or `__init__`)

| Profile.field | Value | Set by |
|---|---|---|
| MapMode | `"NormalToEdge"` on path profiles | `make_profile` |
| AttachmentSupport (`Support` on FreeCAD ≤ 0.21) | `(feature, edge)` | `make_profile` |
| MapPathParameter | `1` | `make_profile` |
| AttachmentOffset.Rotation.Angle | expression `RotationAngle` | `Profile.__init__` |
| AttachmentOffset.Base.x / .y | expressions `OffsetX` / `OffsetY` | `Profile.__init__` |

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

- Which unit do the `App::PropertyFloat` dimensions officially carry (mm is inferred)? Should they become `App::PropertyLength`? TBD (owner: sclMAX)
- Currency of `UnitPrice` and `Price`. TBD (owner: sclMAX)
- Are bevel angles meant to be degrees, and is ±60 the intended limit (no comment or doc states it)? TBD (owner: sclMAX)

See also: [README](README.md) · [States](states.md) · [Flows](flows.md) · [Glossary](../../glossary.md)
