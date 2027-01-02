---
title: Libraries — profile catalogs and custom sections
owner: sclMAX
sources:
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/library_manager_dialog.py
  - freecad/maxproframe/library_archive.py
  - freecad/maxproframe/section_library.py
  - freecad/maxproframe/section_asset_guard.py
  - freecad/maxproframe/file_limits.py
  - freecad/maxproframe/section_capture.py
  - freecad/maxproframe/sketch_section_dialog.py
  - freecad/maxproframe/dxf_section_import.py
  - freecad/maxproframe/dxf_section_dialog.py
  - freecad/maxproframe/custom_section_geometry.py
  - freecad/maxproframe/custom_profile_cards.py
  - freecad/maxproframe/custom_profile_editor.py
  - freecad/maxproframe/safe_xml.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/user_units.py
  - freecad/maxproframe/help_viewer.py
  - freecad/maxproframe/resources/help/library-manager*.md
  - freecad/maxproframe/resources/profiles/*.json
verified: 3bef63fb
status: current
---

# Libraries

The profile catalogs that every profile in a model is picked from: which families
(Square Hollow, IPE, Custom Profile…) and sizes exist, their dimensions, their
material and weight per metre, and for custom profiles the drawn cross-section.
Used by the person modelling frames, through the **Manage Profile Libraries**
command (`MaxProFrame_ManageProfileLibraries`), and read by the profile creation
tool (`create_profiles_tool.py`, `LibraryManager().get_all_profiles()`) and by the scripting factories
(`profile_factory.py:find_profiles`, `make_profile`).

Main use cases:

- Browse the bundled read-only catalogs (`[System]`: metal in metric and in US sizes, aluminium extrusion, wood) and the user's own ones (`[Folder]`, legacy `[User]`).
- Create an empty folder library, or duplicate any library into a new folder (optionally recalculating weights for a new material).
- Edit families and sizes; Save writes the catalog.
- Exchange a folder library as a ZIP (export, import) or register an existing library folder.
- Add a Custom Profile size by capturing a FreeCAD sketch or importing a strict DXF; edit its section later.
- Read the in-app guide (F1 / `?`), deep-linked to the area in focus.

User guides (how to use it, not repeated here): [folder libraries](../../folder-libraries.md),
[library ZIP](../../library-zip.md), [section capture API](../../section-capture.md),
[capture a sketch section](../../sketch-section-capture.md), [DXF section import](../../dxf-section-import.md),
[library UI language](../../library-translations.md), [custom profiles](../../custom-profiles.md).
Terms (stock library, folder library, section asset, …) are defined in the [glossary](../../glossary.md).

## Components (C4 level 3)

```mermaid
flowchart TB
    user["Frame designer"]
    subgraph gui["FreeCAD GUI (in-process, Qt)"]
        cmd["ManageProfileLibrariesCommand"]
        dlg["ProfileLibraryManagerDialog"]
        newdlg["NewLibraryDialog / AddFamilyDialog"]
        cards["CustomProfileCardsView + CustomProfileEditor"]
        cap["SketchSectionReview"]
        dxfui["DXFUnitsDialog + DXFSectionReview"]
        help["HelpDialog (help_viewer)"]
    end
    subgraph core["Library core (Python)"]
        lm["LibraryManager"]
        arc["library_archive"]
        sl["section_library"]
        guard["section_asset_guard"]
        lim["file_limits"]
        sc["section_capture"]
        dxf["dxf_section_import"]
        geo["build_custom_section_face"]
    end
    fs[("Library files: stock dir, user dir, folder libraries, registry")]
    fc["FreeCAD App, Sketcher, Import.readDXF (external)"]
    prof["Profiles feature (create_profiles_tool, profile_factory)"]
    user --> cmd --> dlg
    dlg --> newdlg
    dlg --> cards
    dlg --> cap
    dlg --> dxfui
    dlg --> help
    dlg --> lm
    dlg --> sl
    lm --> arc
    lm --> sl
    cap --> sc
    dxfui --> dxf
    sl --> sc
    sl --> guard
    cards --> guard
    lm --> lim
    arc --> lim
    dxf --> lim
    sc --> geo
    dxf --> geo
    lm --> fs
    arc --> fs
    guard --> fs
    sc --> fs
    sc --> fc
    sl --> fc
    dxf --> fc
    prof --> lm
    prof --> sl
```

| Component | Responsibility | Code |
|---|---|---|
| ManageProfileLibrariesCommand | Registers the command; keeps one live manager per main window (`mw._frameforge_library_manager`) and re-raises it | `library_manager_dialog.py:ManageProfileLibrariesCommand.Activated`, `_is_live_manager` |
| ProfileLibraryManagerDialog | The manager window: library list, families, sizes table/cards, edit buffer and dirty flag, staged section assets, Save. Shows and takes sizes and weights in the units of the user; the table items and the files keep mm and kg/m | `library_manager_dialog.py:ProfileLibraryManagerDialog`, `_UnitDelegate`, `_in_user_unit`; `user_units.py:shown_number`, `stored_number` |
| NewLibraryDialog | Name, material/density, destination folder (default `<user_dir>/<slug>`), "recalculate weights" for duplicates | `library_manager_dialog.py:NewLibraryDialog` |
| AddFamilyDialog | Pick a canonical family and fillet variant | `library_manager_dialog.py:AddFamilyDialog`, `_on_add_family` |
| CustomProfileCardsView / CustomProfileCard | Card view of Custom Profile sizes, kept in sync with the sizes table; thumbnails, drawn one per turn of the event loop while the cards show, and kept for the session | `custom_profile_cards.py` |
| CustomProfileEditor | Edit code, description, weight of one custom size; optionally its section in Sketcher | `custom_profile_editor.py:CustomProfileEditor` |
| SketchSectionReview | Modeless picker of a user-owned sketch to add as a Custom Profile size | `sketch_section_dialog.py:SketchSectionReview` |
| DXFUnitsDialog, DXFSectionReview | Mandatory unit confirmation; modeless review of the imported fixed sketch | `dxf_section_dialog.py` |
| HelpDialog | Shows `resources/help/library-manager.md` (or its translation) at a topic heading | `help_viewer.py:show_help`, `topic_headings`, `guide_path` |
| LibraryManager | Discovery, read, create, register, unregister, save, delete, duplicate; name collisions and the qualified name of a folder library whose name is taken; damaged registry; material immutability | `library_manager.py:LibraryManager` |
| library_archive | Bounded ZIP export and import; never opens `.FCStd` | `library_archive.py:export_library_zip`, `import_library_zip` |
| section_library | Asset path confinement, deferred asset purge, section edit sessions, importing a section into a project document, its provenance hash | `section_library.py` |
| section_asset_guard | Checks a section `.FCStd` without FreeCAD and writes the copy FreeCAD opens | `section_asset_guard.py:read_section_asset`, `repacked_section_asset` |
| file_limits | Reads a library JSON or DXF file only when it is a regular file within the size limit | `file_limits.py:read_bounded_bytes`, `load_bounded_json` |
| section_capture | Copy a sketch into an autonomous one; publish it as `sections/sec_<hex>.FCStd` | `section_capture.py:capture_section_sketch`, `save_section_asset` |
| dxf_section_import | Read-only DXF preflight and native import into a temporary document | `dxf_section_import.py:inspect_dxf`, `import_dxf_section` |
| build_custom_section_face | The custom section contract: exactly one connected region of closed, non-crossing contours | `custom_section_geometry.py:build_custom_section_face` |

## Where untrusted input is validated

This table is the one list of those checks. Library ZIPs, DXF files, folder manifests and `.FCStd` section assets can come from
anyone. The threat analysis is in [threat model](../../security/threat-model.md); the checks the code performs are:

| Input | Check | Code |
|---|---|---|
| Library JSON and DXF files | A regular file (no FIFO or device) of at most `MAX_FILE_BYTES` = 64 MiB, checked before it is opened and counted while it is read. Covers the registry, `library.json`, user and stock catalogs, the manifest being exported and the DXF | `file_limits.py:read_bounded_bytes`, `load_bounded_json` |
| ZIP member names | Rejects non-string/empty, `\`, `:`, NUL, leading `/`, empty, `.` or `..` segments; NFC + casefold for duplicate detection | `library_archive.py:_member_name` |
| ZIP directory | At most `MAX_MEMBERS` = 4096 members; each declared size ≤ `MAX_MEMBER_BYTES` = 64 MiB; declared total ≤ `MAX_EXPANDED_BYTES` = 256 MiB; rejects duplicate names, `orig_filename` ≠ `filename`, directories, non-regular modes (symlinks, devices), encrypted members (`flag_bits & 1`), compression other than stored/deflated | `library_archive.py:_index` |
| ZIP streamed bytes | Actual bytes counted in 64 KiB chunks against the same per-member and total limits | `library_archive.py:_stream` |
| ZIP content | `library.json` at root required; catalog validated; member set must equal `{library.json} ∪ declared assets` exactly; files created with exclusive mode `xb` in a scratch dir. What a `.FCStd` member holds is not checked here but when it is used (section rows below) | `library_archive.py:_stage` |
| Catalog (ZIP import and export) | Folder catalog shape; named `_metadata`; no absolute path (`/`, `\`, `X:`) in any string at any depth; no non-finite float; `sizes` and each size are dicts; every `asset_path` is a safe member name, confined, and ends in `.fcstd` (case-insensitive); no two assets with the same normalized name | `library_archive.py:_catalog` |
| Catalog shape (register, create, save, duplicate) | Root dict; every non-`_` family a dict; `_metadata` dict with non-empty string `name` (when required) and `material`; `density` finite and > 0. Not run when a library is only listed or loaded (`get_library`, `get_all_profiles`) | `library_manager.py:LibraryManager._validate_folder_catalog_data` |
| Manifest location | `library.json` must not be a symlink escaping the folder root | `library_manager.py:LibraryManager._validate_not_symlink_escape` |
| Registry file | Writes: corrupt JSON, schema or nesting, or a file over the size limit, raises (fail closed); only a missing file means "no folders". Listing and lookups (`_read_registry`) keep stock and legacy libraries, report the problem (`get_registry_error`) and leave the file unchanged | `library_manager.py:LibraryManager._load_registry` |
| Asset path in any catalog | Relative, no drive `:`, no `..` before or after normalization, first segment `sections`, `sections/` itself inside the root, real path inside `sections/` | `section_library.py:resolve_and_validate_asset_path` |
| Section `.FCStd` before FreeCAD opens it | ZIP limits (4096 members, 64 MiB per member, 256 MiB in total), stored or deflated, not encrypted; `Document.xml` first, no data before the first member, no names equal but for case, local-header names equal to the directory; `Document.xml` in UTF-8, parsed through `safe_xml`, no namespaces; at least one object, and only `Sketcher::SketchObject` ones (more than one is accepted, see [states](states.md#findings) 11); no Python objects or Python types; no links to other documents. FreeCAD then opens a repacked copy holding only `Document.xml` and the members it names (no `GuiDocument.xml`); an unreadable file is reported as unreadable (`SectionAssetUnreadable`), not refused (`SectionAssetRefused`) | `section_asset_guard.py:read_section_asset`, `repacked_section_asset` |
| Export output | Must be outside the source folder; never overwrites (`os.lexists`, then `os.link` or exclusive `xb` copy); symlinked asset path components refused; the produced ZIP is re-read through `_stage` before publication | `library_archive.py:export_library_zip` |
| DXF text | Binary DXF and NUL bytes refused; even line count; integer group codes; only closed (`70` ∈ {1, 129}) `LWPOLYLINE`/`POLYLINE` entities; flat at Z = 0 with +Z normal, no width, finite numbers, vertex count matches; unknown `$INSUNITS` needs an explicit unit | `dxf_section_import.py:_records`, `_inspect` (from `inspect_dxf`), `_flat`, `_vertices`, `_number` |
| DXF native result | The native reader gets a private copy of exactly the checked bytes, never the chosen file. Import settings must be "No" for join/hidden blocks/layout; finite positive scale; edge and wire counts equal the preflight counts; only lines and circular arcs; result fully constrained; section contract holds | `dxf_section_import.py:import_dxf_section` |
| Section geometry (captured, DXF, edited) | Exactly one connected material region, closed, non-crossing, positive area | `custom_section_geometry.py:build_custom_section_face` |
| `Document.xml` of a section | Parsed with DTD and entity declarations refused (defusedxml when installed, otherwise expat pre-scan) | `safe_xml.py:fromstring`, from `section_asset_guard.py:_parse` |
| Section shape drawn in thumbnails | Only a `.brp` the guard kept; the face must be valid with a positive area | `custom_profile_cards.py:_section_face_from_checked_asset` |
| `.FCStd` opened by FreeCAD | `App.openDocument` gets only the repacked copy, after path confinement; the object must be a `Sketcher::SketchObject`. Exception: an asset the user already has open in FreeCAD is reused as it is, without the guard | `section_library.py:SectionEditSession.open`, `get_or_import_section_sketch`, `recalculate_custom_profile_weight`, `custom_profile_cards.py:render_custom_section_thumbnail` (fallback) |

Not limited: the size of the ZIP file itself (its members are), and the memory and time a file within the
limits takes once parsed. The remaining risks are in the [threat model](../../security/threat-model.md).

## Depends on / used by

- Uses: FreeCAD `App` documents and `Sketcher` (section capture and edit), `Import.readDXF` (DXF), `Part` (faces), the FreeCAD parameter store (`ff_tools.py:get_param_group`, window geometry), the file system (catalog directories, see [data](data.md)). Configuration such as `MAXPROFRAME_USER_PROFILES_DIR` is listed in [config](../../operations/config.md).
- Used by: [profiles](../profiles/README.md) — `create_profiles_tool.py` reads all catalogs through `LibraryManager.get_all_profiles` and imports Custom Profile sections into the project through `section_library.py:get_or_import_section_sketch` / `find_existing_section_sketch` / `find_imported_section_sketch`. `profile_factory.py:find_profiles` and `make_profile` read the same catalogs for scripts and agents ([scripting](../../scripting.md)); without a `material`, `make_profile` takes the first library in listing order (`[Folder]` and `[User]` before `[System]`) that has the family and size (`profile_factory.py:_catalog_section`).

## Open questions

- Should the export action be available for legacy `[User]` libraries? The button is still enabled for them but the backend refuses (see [states](states.md#findings)). TBD (owner: sclMAX)
- Answered: DXF files, library JSON files and `.FCStd` members have the ZIP limit of 64 MiB per file (`file_limits.py`, `section_asset_guard.py`; [threat model](../../security/threat-model.md) Q4).
- Are legacy `[User]` JSON libraries (`<user_dir>/*.json`) meant to be migrated or retired? The manager window still reads, saves and deletes them but never creates one (New Library always creates a folder library); only the Python API `LibraryManager.save_user_library` can. TBD (owner: sclMAX)

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Context](../../architecture/c4-context.md) · [Errors](../../operations/errors.md) · [Threat model](../../security/threat-model.md)
