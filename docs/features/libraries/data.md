---
title: Libraries — data model
owner: sclMAX
sources:
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/library_manager_dialog.py
  - freecad/maxproframe/library_archive.py
  - freecad/maxproframe/section_library.py
  - freecad/maxproframe/section_capture.py
  - freecad/maxproframe/section_asset_guard.py
  - freecad/maxproframe/file_limits.py
  - freecad/maxproframe/custom_profile_editor.py
  - freecad/maxproframe/dxf_section_import.py
  - freecad/maxproframe/ff_tools.py
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/resources/profiles/*.json
verified: 5027b899
status: current
---

# Libraries — data model

All library data is JSON and FreeCAD files on disk; there is no database. One
catalog format serves the three library kinds; they differ in where the file
lives and who may write it ([states](states.md) has their lifecycles).

| Kind (list tag) | Catalog file | Writable | Discovered by |
|---|---|---|---|
| Stock (`[System]`) | `freecad/maxproframe/resources/profiles/<file>.json` (`metal.json`, `metal_us.json`, `wood.json`, `aluminium_extrusion.json`) | No | `LibraryManager.list_libraries`, `stock_dir` = `get_default_stock_profiles_dir()` |
| Legacy user (`[User]`) | `<user_dir>/<slug>.json` | Yes, `save_user_library` | `list_libraries`, top-level `*.json` of `user_dir` |
| Folder (`[Folder]`) | `<folder>/library.json` plus `<folder>/sections/*.FCStd` | Yes, `save_folder_library` | `list_libraries`, folders listed in the registry |

`user_dir` (`library_manager.py:get_default_user_profiles_dir`) is, in order:
the environment variable `MAXPROFRAME_USER_PROFILES_DIR`; else
`FreeCAD.getUserAppDataDir()/MaxProFrame/profiles`; else (no FreeCAD, e.g. CLI tests)
`$XDG_DATA_HOME` or `~/.local/share`, then `/FreeCAD/MaxProFrame/profiles`.
A new folder library defaults to `<user_dir>/<sanitize_library_name(name)>`
(`LibraryManager.get_default_library_folder`).

Library names are compared by their name key (`library_manager.py:library_name_key`: NFKC, invisible
characters dropped, stripped, case-folded). The plain name goes to the first library in the order legacy user, stock,
registered folders (registry order); a later folder library with a taken key is listed and looked up as
`<name> (<folder name>)`, numbered if that is taken too (`LibraryManager._library_listing`, `_qualified_name`). The
qualified name is not written to that library's `library.json`; the entry keeps its own text in `library_name`.

The qualified name depends on what else is registered: when the library that holds the plain name is unregistered, the
other one gets it back. Profiles store the listed name in `Material`, so it can then stop matching, or match another
library.
> Inferred: from `LibraryManager._library_listing` and `profile.py:Profile`; not reproduced in a project.

Every library JSON is read through `file_limits.py:load_bounded_json` (the registry through `read_bounded_bytes`), at
most 64 MiB; see [the checks](README.md#where-untrusted-input-is-validated).

```mermaid
erDiagram
    REGISTRY ||--o{ FOLDER_LIBRARY : "lists by path"
    FOLDER_LIBRARY ||--|| CATALOG : "library.json"
    FOLDER_LIBRARY ||--o{ SECTION_ASSET : "sections/"
    STOCK_FILE ||--|| CATALOG : "is a"
    LEGACY_USER_FILE ||--|| CATALOG : "is a"
    CATALOG ||--o| METADATA : "_metadata"
    CATALOG ||--o{ FAMILY : "non-underscore keys"
    FAMILY ||--o{ SIZE : "sizes"
    SIZE }o--o| SECTION_ASSET : "asset_path"
    SECTION_ASSET ||--|| SECTION_SKETCH : "contains"
    LIBRARY_ZIP ||--|| CATALOG : "library.json"
    LIBRARY_ZIP ||--o{ SECTION_ASSET : "declared members"
    IMPORTED_SKETCH }o--|| SECTION_ASSET : "provenance"
    REGISTRY {
        int version "always 1"
        list folders "canonical absolute paths"
    }
    METADATA {
        string name "display name"
        string material "immutable after creation"
        float density "g per cm3"
        bool is_folder
        string cloned_from "source library name"
    }
    FAMILY {
        string family_key "display key"
        string canonical_family "optional"
        string norm
        string unit
        bool fillet
    }
    SIZE {
        string code "key in sizes"
        string Height "mm"
        string Width "mm"
        string Thickness "mm"
        string Weight "kg per m"
        string asset_path "Custom Profile only"
        string object_name
        string asset_id
    }
    SECTION_ASSET {
        string file "sections/sec_hex.FCStd"
    }
    IMPORTED_SKETCH {
        string FF_Provenance "hash of the library root"
        string FF_AssetPath
        string FF_ObjectName
        string FF_AssetId
    }
```

## Data dictionary

### Registry — `<user_dir>/.registry/folders.json`

| Field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| `version` | int | Schema marker | `1` | — | `LibraryManager._save_registry` |
| `folders` | list of string | Registered folder libraries | Canonical (`os.path.realpath`) paths, de-duplicated; a bare list root is also accepted on read | — | `_save_registry`, via `create_folder_library`, `register_folder_library`, `unregister_folder_library` |

The path is `LibraryManager.registry_path` (constructor argument, default above).
Writes go to a `mkstemp` file in the same directory, `fsync`, then `os.replace`.

### Catalog — `_metadata`

Stock catalogs have no `_metadata`, but for `metal_us.json` (its name would be "Metal Us"); their name, material and density are derived
(`LibraryManager._extract_library_metadata`): name from the file name
(`metal.json` → "Metal"), material from `STANDARD_DENSITIES` or from the name
(`alumin` → Aluminium 2.70, `wood`/`mader` → Wood (Soft) 0.55, otherwise Steel 7.85).
The same fallback applies to any catalog missing these fields, and to one that cannot be read: a folder library
with an unreadable `library.json` is listed as "Library".

| Field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| `_metadata.name` | string | Display name, the library identity across the app | Non-empty; unique by name key across stock, legacy user and registered folders when a library is created, renamed, registered, duplicated or imported (`_check_name_collision`); required for register and ZIP. A save that keeps the exact name is not checked and keeps it byte for byte | — | `create_folder_library`, `save_folder_library`, `save_user_library`, `duplicate_library` |
| `_metadata.material` | string | Material used for weights | Non-empty; the UI offers the keys of `STANDARD_DENSITIES`: Aluminium, Steel, Stainless Steel, Copper, Brass, Wood (Soft), Wood (Hard). Immutable once written: saving another value raises "Library material is immutable…" | — | `create_folder_library`, `duplicate_library`; preserved by `save_folder_library` / `save_user_library` |
| `_metadata.density` | number | Density for weight calculation | Finite, > 0; default `STANDARD_DENSITIES[material]`, else 7.85 | g/cm³ (= kg/dm³) | same as material |
| `_metadata.is_folder` | bool | Marks a folder library manifest | `true` | — | `create_folder_library`, `save_folder_library`, `duplicate_library` |
| `_metadata.cloned_from` | string | Source of the duplicate, as given: its listed name (qualified if it was), or its folder path from `duplicate_folder_library` | Any | — | `duplicate_library`; removed from the exported copy by `library_archive.export_library_zip` |

### Catalog — family (any key not starting with `_`)

| Field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| key | string | Family display key | Canonical name; `<canonical> (Fillet)` for a fillet variant; `<canonical> (No Fillet)` when the plain key is already taken | — | `ProfileLibraryManagerDialog._on_add_family` |
| `canonical_family` | string | Geometry family the key stands for; absent means the key itself | One of `KNOWN_FAMILIES` (`library_manager.py`) | — | `_on_add_family`, `_activate_custom_section_family`; read by `get_canonical_family` |
| `norm` | string | Standard the sizes follow | Free text (stock: `EN10025`, `EN 10210/10219`, …; new: `Custom`) | — | `_on_add_family`, `_commit_current_family_edits` (norm field) |
| `unit` | string | Unit label | Stock files contain `Metric Units`, `Metric Unit`, `Metric Units ` | — | `_on_add_family` (`Metric Units`); no reader found |
| `fillet` | bool | Fillet variant of the family geometry | — | — | `_on_add_family`; read for C weights and images |
| `sizes` | object | Size code → size entry | — | — | `_commit_current_family_edits` |

### Catalog — size entry (`sizes.<code>`)

Dimension values are stored as strings of numbers (the table text,
`_commit_current_family_edits`). Columns: `ProfileLibraryManagerDialog.TABLE_COLUMNS`. The units below are the stored
ones; the manager may show others (`user_units.py:user_list_units`).

| Field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| code (key) | string | Size code shown to the user | Non-empty, unique in the family (else "Duplicate size codes found…") | — | sizes table, card, `CustomProfileEditor` |
| `Height`, `Width` | string | Outer dimensions | Numeric text; equal-side families (`EQUAL_SIDE_FAMILIES`) store the side in both | mm | table; for custom sections from the sketch bounding box |
| `Thickness`, `Flange Thickness`, `Radius1`, `Radius2` | string | Section parameters | Numeric text; `"0.0"` for custom sections | mm | table |
| `Lip Length` | string | C-profile lip | Numeric text; committed only when the canonical family is `C` | mm | table |
| `Weight` | string | Linear mass | Numeric text; for Custom Profile a finite number > 0 (checked on commit) | kg/m | table, `_recalculate_row_weight`, `_on_calc_weight`, section add/edit, `duplicate_library` |
| `asset_path` | string | Section file of a Custom Profile size | `sections/sec_<32 hex>.FCStd`, `/` separators (`portable_asset_path` rewrites `\` stored by 1.0.0 on Windows) | — | `section_capture.save_section_asset` via `_add_dxf_section` / `apply_section_edit` |
| `object_name` | string | Sketch object name inside the asset | Native FreeCAD object name | — | same |
| `asset_id` | string | Stable asset identity | `sec_<32 hex>` (`uuid4().hex`) | — | same |
| `Description` | string | Optional note | Free text | — | `_add_dxf_section`, `CustomProfileEditor.accept` |

### Section asset — `<folder>/sections/sec_<hex>.FCStd`

A FreeCAD document holding one autonomous `Sketcher::SketchObject` (no external
geometry, no attachment, identity placement), written by
`section_capture.save_section_asset`: built in a private `sections/.workspace_*`
directory, then `os.replace`d into place; an existing file is never overwritten.
FreeCAD's own `GuiDocument.xml` may be in the file; MaxProFrame never reads it. FreeCAD opens only a checked,
repacked copy, in a temporary folder deleted after use (`section_asset_guard.py:repacked_section_asset`).
Assets are never rewritten in place: an edit publishes a new file and the old
one is purged on Save if nothing references it (`section_library.purge_unreferenced_assets`).

### Library ZIP

| Member | Rule | Code |
|---|---|---|
| `library.json` | Required at the root; catalog with named `_metadata`; `cloned_from` removed on export; asset paths with `/` | `library_archive._stage`, `export_library_zip` |
| `sections/…FCStd` | Exactly the declared `asset_path` values, no other member, no directory entries | `library_archive._stage`, `_catalog` |

Limits (`library_archive.py`): `MAX_MEMBERS` 4096, `MAX_MEMBER_BYTES` 64 MiB,
`MAX_EXPANDED_BYTES` 256 MiB, read in `CHUNK_BYTES` 64 KiB chunks.

### Section imported into a project document

`section_library.get_or_import_section_sketch` copies the asset sketch into the
model document and tags it (property group `MaxProFrame`); the [profiles](../profiles/README.md)
feature uses the tags to reuse one copy per asset.

| Property | Type | Meaning |
|---|---|---|
| `FF_Provenance` | App::PropertyString | `sha256:` and the 64 hex digits of the SHA-256 of the canonical library root (`section_library.py:provenance_of`); never the path |
| `FF_AssetPath` | App::PropertyString | Normalized `asset_path` |
| `FF_ObjectName` | App::PropertyString | Source sketch name |
| `FF_AssetId` | App::PropertyString | Source `asset_id` (may be empty) |

Up to v1.17.1 `FF_Provenance` held the canonical root itself. That value is still recognised
(`section_library.py:provenance_matches`), and every one in a document is replaced by its hash when MaxProFrame reuses
or finishes importing a section there (`_replace_legacy_provenance`). Looking for a match only reads
(`find_existing_section_sketch`, `find_imported_section_sketch`). The hash follows the path: a library moved to
another folder is another source, and its sections are imported again.

### Preferences

| Key (group `User parameter:BaseApp/Preferences/Mod/MaxProFrame`) | Type | Meaning | Written by |
|---|---|---|---|
| `LibraryManagerGeometry` | string (hex) | Manager window geometry | `ProfileLibraryManagerDialog._save_window_geometry` on close |
| `LibraryManagerSplitterState` | string (hex) | Splitter layout | same |

`dxf_section_import._native_defaults` temporarily sets `DxfImportMode` (Int, 2) and
`dxfUseLegacyImporter` (Bool, false) in `…/Preferences/Mod/Draft` and restores the
previous values and types afterwards. All settings are catalogued in [config](../../operations/config.md).

## Units and rounding

- Linear weight `calculate_linear_weight`: area (mm²) × density (g/cm³) / 1000 → kg/m, rounded to 3 decimals. HEA/HEB/HEM/IPE/IPN/UPE/UPN use the approximation width × height (comment: "Preserve the existing approximation"); families not listed (T-Slot, V-Slot, Custom Profile, …) raise "Theoretical weight calculation is not supported…".
- Custom section `compute_sketch_dimensions_and_weight`: face area × density × 0.001, rounded to 4 decimals; height and width rounded to 4. The manager stores Height/Width with 1 decimal; Weight with `.8g` when a section is added (`_add_dxf_section`) and `.2f` after an edit (`SectionEditSession.apply`) or when `duplicate_library` recalculates a Custom Profile size (`recalculate_custom_profile_weight`, 4 decimals before formatting).

## Retention

Libraries stay until the user removes them: `delete_user_library` deletes a legacy
user file; `unregister_folder_library` only removes the registry entry and keeps the
folder; stock files are never deleted. Section assets are deleted only by
`purge_unreferenced_assets` (on Save) and by `_cleanup_uncommitted_staged_new_assets`
(unsaved new assets). No other retention rule exists in code.
