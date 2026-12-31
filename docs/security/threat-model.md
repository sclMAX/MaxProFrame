---
title: Threat model — files from other people (STRIDE)
owner: sclMAX
sources:
  - freecad/maxproframe/library_archive.py
  - freecad/maxproframe/safe_xml.py
  - freecad/maxproframe/section_asset_guard.py
  - freecad/maxproframe/file_limits.py
  - freecad/maxproframe/section_library.py
  - freecad/maxproframe/section_capture.py
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/library_manager_dialog.py
  - freecad/maxproframe/custom_profile_cards.py
  - freecad/maxproframe/custom_section_geometry.py
  - freecad/maxproframe/dxf_section_import.py
  - freecad/maxproframe/dxf_section_dialog.py
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/profile_factory.py
  - freecad/maxproframe/agent_tools.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/proxy_restore.py
  - odd/tasks/portable-custom-libraries.md
  - odd/tasks/folder-libraries-zip.md
  - odd/tasks/addons-220-review.md
  - odd/tasks/library-security.md
verified: a65d5221
status: current
---

# Threat model

MaxProFrame runs inside the user's FreeCAD process, has no server, no network calls and no accounts
([context](../architecture/c4-context.md)). The only inputs it takes from other people are files. This
document covers exactly those (agreed scope: "Yes, imports only", `odd/tasks/architecture-docs.md` S4):

| # | Boundary | What crosses it | Entry points |
|---|---|---|---|
| B1 | Library ZIP import (and its mirror, ZIP export) | An archive with `library.json` and `sections/*.FCStd` | `library_archive.py:import_library_zip`, `export_library_zip` |
| B2 | Folder library in a shared or synced folder | `library.json` and `sections/` written by someone else, registered in place | `library_manager.py:LibraryManager.register_folder_library`, `list_libraries`, `get_library` |
| B3 | `.FCStd` section assets | FreeCAD documents read by MaxProFrame or opened by FreeCAD | `section_asset_guard.py:read_section_asset`, called from `custom_profile_cards.py:render_custom_section_thumbnail` and `section_library.py:get_or_import_section_sketch`, `SectionEditSession.open`, `recalculate_custom_profile_weight` |
| B4 | DXF section import | An ASCII DXF picked by the user | `dxf_section_import.py:inspect_dxf`, `import_dxf_section` |
| B5 | Folder-library registry | `<user_dir>/.registry/folders.json`, the local list of registered folders | `library_manager.py:LibraryManager._load_registry`, `_save_registry` |

The checks the code performs on each input are listed once, in
[Libraries — where untrusted input is validated](../features/libraries/README.md#where-untrusted-input-is-validated);
this document names the threats and links to those checks by `path:symbol`. Terms (folder library, section asset,
library ZIP) are in the [glossary](../glossary.md); the file layouts are in [libraries data](../features/libraries/data.md).

```mermaid
flowchart LR
    subgraph other["Other people (untrusted)"]
        zip["Library ZIP"]
        shared["Shared or synced folder<br/>library.json + sections/"]
        dxf["DXF file"]
    end
    subgraph mpf["MaxProFrame (FreeCAD process)"]
        arc["library_archive<br/>stage + validate"]
        lm["LibraryManager<br/>register, list, save"]
        conf["resolve_and_validate_asset_path"]
        guard["section_asset_guard<br/>check + repacked copy"]
        cards["Thumbnails<br/>BREP"]
        imp["get_or_import_section_sketch<br/>SectionEditSession"]
        dxfi["dxf_section_import<br/>preflight + checks"]
    end
    subgraph local["Local user data"]
        libs[("Folder libraries<br/>user_dir/slug")]
        reg[("Registry<br/>.registry/folders.json")]
        proj[(".FCStd project")]
    end
    subgraph fc["FreeCAD runtime (out of scope)"]
        open["App.openDocument"]
        readdxf["Import.readDXF"]
    end
    zip --> arc --> libs
    arc --> lm
    shared --> lm
    lm --> reg
    lm --> conf
    conf --> guard
    guard --> cards
    guard --> imp
    cards -. "fallback, repacked copy" .-> open
    imp -- "repacked copy" --> open
    imp --> proj
    dxf --> dxfi --> readdxf
```

## Out of scope

- FreeCAD itself: what `App.openDocument` does while loading a document, the native DXF reader (`Import.readDXF`)
  and the OpenCascade BREP reader (`Part.Shape.importBrepFromString`). The code says so for documents: "native FCStd
  lifecycle validation remains the runtime's responsibility" ([library ZIP guide](../library-zip.md)). What MaxProFrame
  does before handing a file to FreeCAD is in scope (see B3).
- Project `.FCStd` documents exchanged between users: not an import path of MaxProFrame (S4 covers library ZIP, DXF
  and section assets only). MaxProFrame reads one itself, in the GUI, when objects open without their view data:
  `view_restore.py:_saved` parses its `Document.xml` through `safe_xml`, without a size limit, once FreeCAD is already
  loading that same file. The project repair reads it the same way, and takes the class of each proxy from a fixed table
  (`proxy_restore.py:KINDS`, `PIECES`), never from a name in the file.
- Anyone who can already write as the user's OS account (the user data directory, FreeCAD preferences).
- Concurrent edits of a synced folder: left to the user's sync tool by decision ("una persona por vez, si hay
  concurrencia que lo maneje el sistema de sincorizacion", `odd/tasks/portable-custom-libraries.md` S6).
- Authentication, roles and data classification: there are none (S4: no `auth.md`, no `data-classification.md`).

## B1 — Library ZIP import and export

| STRIDE | Threat | Mitigation in place (code) | Residual risk | Open question |
|---|---|---|---|---|
| S | An archive takes the name of a library the user already has, so the user picks the wrong one | `library_archive.py:import_library_zip` calls `LibraryManager._check_name_collision` before claiming a folder; names are compared by `library_name_key`; destination must not exist (`os.path.lexists`) | Nothing says who made an archive; any name not already used is accepted, look-alikes from other scripts included (B2/S) | Q1, Q8 |
| T | Zip-slip: a member writes outside the staging folder, overwrites a file, or plants a symlink | `library_archive.py:_member_name` (no `\`, `:`, NUL, leading `/`, empty/`.`/`..` segments); `_index` (regular files only, no duplicates after NFC + casefold); `_stage` (exact member set, files opened `xb` in a fresh `TemporaryDirectory`); `_catalog` → `section_library.py:resolve_and_validate_asset_path`; no `extractall` | Windows reserved names (`CON`, `NUL`…) are not refused by `_member_name`; Windows filesystem behavior is "not verified" ([library ZIP guide](../library-zip.md)) | Q2 |
| R | An imported library keeps no record of the archive it came from | None | No way to tell later which archive a folder library came from | Q1 |
| I | Export leaks machine-local data: absolute paths, the source of a duplicate, unrelated files | `library_archive.py:export_library_zip` drops `_metadata.cloned_from`, `_catalog` rejects any absolute path at any depth, only declared assets are written, symlinked asset paths refused, registry never exported | Section assets are copied byte for byte; any metadata FreeCAD wrote inside them (`asset_doc.saveAs` in `section_capture.py:save_section_asset`) goes with them | Q3 |
| D | Zip bomb or huge archive exhausts memory or disk | `library_archive.py:_index` (`MAX_MEMBERS`, declared `MAX_MEMBER_BYTES`, `MAX_EXPANDED_BYTES`, stored/deflated only, no encryption); `_stream` counts the bytes actually written in `CHUNK_BYTES` chunks | > Inferred: `zipfile.ZipFile` reads the whole central directory before `_index` counts members, so the member limit does not bound that read; the same holds for a section `.FCStd` (`section_asset_guard.py:read_section_asset`). What the inner members of a `.FCStd` expand to is bounded when it is used (B3/D) | — |
| E | Import runs code or opens a document | `library_archive.py` module docstring: "Native sketches are never opened here"; `.FCStd` members are copied as bytes; a failed import removes only the folder it created (`shutil.rmtree(destination)`) | Import does not look inside the `.FCStd` members: a library with a harmful section imports without a warning, and each section is checked only when it is used (B3) | — |

## B2 — Folder library in a shared or synced folder

The portable design expects folders on shared drives ("podria elejir una carpeta de google drive (sincronizada)",
`odd/tasks/portable-custom-libraries.md` S3). Registering one never writes to it
(`library_manager.py:LibraryManager.register_folder_library` docstring); other people can keep changing it afterwards.

| STRIDE | Threat | Mitigation in place (code) | Residual risk | Open question |
|---|---|---|---|---|
| S | Someone edits the shared `library.json` after registration so its `_metadata.name` equals a stock or legacy library | `_check_name_collision` runs on create, register, save, duplicate and ZIP import. On read, `LibraryManager._library_listing` gives the plain name to legacy `[User]` libraries, then stock, then registered folders in registry order; a later folder whose name key (`library_name_key`: NFKC, invisible characters dropped, stripped, case-folded) is taken is listed as `<name> (<folder>)`, and every lookup (`_find_listed_library`) resolves names the same way. The Library Manager names each renamed library (`library_manager_dialog.py:_show_library_notices`) | Look-alikes from other scripts (homoglyphs, e.g. a Cyrillic "М" in "Мetal") have a different key, so they are listed under their own plain name next to the stock library they imitate; the Library Manager shows the `[Folder]` tag, but the material combo of Create Profiles (`create_profiles_tool.py`, `combo_material`) and `profile_factory.py:find_profiles` give only the listed name. Without a `material`, `make_profile` takes the first library that has the family and size, and folder libraries come before stock ones (`profile_factory.py:_catalog_section`, `library_manager.py:_listing_order`), so a shared library can supply the dimensions a script or agent expects from the stock catalog | Q8, Q10 |
| T | Someone replaces a section asset or the catalog values (dimensions, weight, material) | Profiles placed in a project keep a document-local copy of the section (`section_library.py:get_or_import_section_sketch` → `capture_section_sketch`), so existing projects do not change; the material of a folder library is immutable on save (`LibraryManager.save_folder_library`) | Nothing detects a changed asset or catalog (no hash or signature); new profiles use whatever the folder holds. Its library, family and size names reach an AI agent as they are in the file (`agent_tools.py:find_profiles`) | Q1, Q11 |
| R | Who changed a shared library is unknown | None; left to the sync tool (S6) | — | — |
| I | Saving writes outside the folder | `_validate_not_symlink_escape` on `library.json`; `section_capture.py:save_section_asset` refuses a `sections` symlink escaping the root and publishes with `os.replace` from a temp dir inside `sections/` | — | — |
| D | A huge or deeply nested `library.json` stalls the manager | Every library JSON (registry, folder `library.json`, user and stock catalogs, the export manifest) is read through `file_limits.py:load_bounded_json`: refused above 64 MiB (`MAX_FILE_BYTES` = `library_archive.MAX_MEMBER_BYTES`) before it is read whole, read in chunks, and only when it is a regular file (a FIFO or device named `library.json` is refused without blocking); an oversize manifest behaves like any unreadable one (listed under its fallback name, never read, `get_library` raises), and too deep nesting is a corrupt manifest | > Inferred: a catalog within the limit is still parsed whole in the GUI thread, and every lookup by name reads all of them again (`_find_listed_library`). The shape is checked at registration, not on load: a shared `library.json` changed later so that a family is not a dictionary is still handed over by `get_all_profiles` (reproduced with `LibraryManager` alone), and `find_profiles` then fails for every library, not only that one (read, not run) | — |
| E | An `asset_path` points outside the library (`../`, absolute, symlink) | `section_library.py:resolve_and_validate_asset_path` on every use: relative, no drive, no `..` before or after normalization, under `sections/`, `sections/` and the real target inside the root | Registration validates the catalog shape only, not each asset ("Existing-folder registration does not validate every referenced asset", `odd/tasks/folder-libraries-zip.md` L4); a bad path fails when used | — |

## B3 — `.FCStd` section assets

Assets arrive through B1 or B2. MaxProFrame reads them in two ways:

1. **Without FreeCAD loading them**: `section_asset_guard.py:read_section_asset` opens the file as a ZIP, checks it and
   parses `Document.xml` with `safe_xml.py:fromstring` (no DTD, no entity declarations; defusedxml when
   installed, otherwise an expat pre-scan — decided in `odd/tasks/addons-220-review.md` S3, "Import opcional + guard").
   For a thumbnail, `custom_profile_cards.py:_section_face_from_checked_asset` then reads the checked `.brp` into
   `Part.Shape.importBrepFromString`.
2. **Loaded by FreeCAD** (`App.openDocument`) in `section_library.py:get_or_import_section_sketch` (inserting a custom
   profile), `SectionEditSession.open` (editing a section), `recalculate_custom_profile_weight` and the thumbnail
   fallback of `custom_profile_cards.py:render_custom_section_thumbnail`. Each first passes
   `resolve_and_validate_asset_path` and then `section_asset_guard.py` (`read_section_asset`, `repacked_section_asset`):
   the asset is read without FreeCAD with the ZIP limits, checked, and **repacked** into a private temporary folder
   with only `Document.xml` (first) and the members it names; `GuiDocument.xml` is never read or copied. FreeCAD only ever opens that copy, never the library file;
   the copy is removed after use. One exception: when the user already has the library file open in FreeCAD,
   `get_or_import_section_sketch` takes the sketch from that document; FreeCAD loaded it, not MaxProFrame, and the
   guard is not run.

Thumbnails are drawn whenever Custom Profile cards are shown (`custom_profile_cards.py`, `create_profiles_tool.py`),
so browsing a library can reach the second path.

| STRIDE | Threat | Mitigation in place (code) | Residual risk | Open question |
|---|---|---|---|---|
| S | The asset holds another kind of object under the catalog's `object_name` | Before FreeCAD loads it, `section_asset_guard.py:read_section_asset` requires every `Document.xml` object to be a `Sketcher::SketchObject`, and refuses archives FreeCAD and Python would read differently (a member before `Document.xml`, data before the first member, names equal but for case, a local-header name that differs from the directory) and any XML namespace; the type checks after loading and the section contract (`custom_section_geometry.py:build_custom_section_face`) remain | A `Document.xml` that is not UTF-8, by declaration, byte-order mark or content, is refused, so Python's parser and FreeCAD's Xerces read the same text. Several sketches in one asset are accepted: import uses the catalog's `object_name`, `SectionEditSession.open` the first one. A thumbnail draws the stored shape, not the sketch geometry; an import compares both (`section_capture.py:capture_section_sketch`: area, wires, bounds) | — |
| T | Editing or weighing a section modifies the shared asset | Edits go to a new working document and are published as a new asset (`SectionEditSession.open`, `apply`); weight and thumbnail fallback use a temp copy | — | — |
| R | — | Provenance on the project copy: `FF_Provenance`, `FF_AssetPath`, `FF_AssetId`, `FF_ObjectName` (`get_or_import_section_sketch`); `FF_Provenance` holds `sha256:` and the hash of the canonical library root (`section_library.py:provenance_of`), never the path | — | — |
| I | XML external entities read local files; the local library path travels with shared projects | `safe_xml.py:fromstring` refuses DTD and entity declarations in any encoding. `FF_Provenance` stores a hash of the canonical library root; an older absolute value is still recognised and replaced by the hash when MaxProFrame reuses or imports a section in that document (`_replace_legacy_provenance`); a saved project holds no part of the root path (verified, `odd/tasks/library-security.md`) | The hash has no salt: someone holding the project can confirm a guessed path (`/home/<user>/…`) with one SHA-256; documents never touched again keep their old absolute value; the library display name, which can be the folder name, is saved in each profile's `Material` | Q3 |
| D | Billion-laughs XML, or a `.FCStd` whose internal members expand to gigabytes | `safe_xml.py` (no entity expansion); every member is read through `section_asset_guard.py:_read_member`, which checks the declared size and counts the inflated bytes against 64 MiB, with the ZIP limits on member count and total size (`library_archive.MAX_MEMBERS`, `MAX_EXPANDED_BYTES`) | — | — |
| E | Loading a crafted document runs code | Confirmed possible: FreeCAD 1.1.2 fixed arbitrary module import ([CVE-2026-34789](https://www.cve.org/CVERecord?id=CVE-2026-34789)), but `PropertyPythonObject` still instantiates classes of installed workbenches and add-ons on restore; a probe ran MaxProFrame's own `ParametricLine.onDocumentRestored` from a crafted asset. The guard refuses any `<Python>` element and any type containing "Python" in `Document.xml`, and any link to another document (`XLink` types, `XLinks` / `DocMap` elements); `GuiDocument.xml` (view providers, camera) is left out of the copy FreeCAD opens | An asset the user opens in FreeCAD directly is not checked. Expressions of the sketch are allowed: `capture_section_sketch` evaluates them, tries them in the project document and keeps those that use only the sketch itself (one naming another document without its XLinks does not open it, `tests/test_section_asset_guard_callers.py`) | — |

## B4 — DXF section import

| STRIDE | Threat | Mitigation in place (code) | Residual risk | Open question |
|---|---|---|---|---|
| S | Units in the file make the section silently 25.4 or 1000 times off | `inspect_dxf` never guesses units; unknown `$INSUNITS` needs `unit_override`; the GUI confirms units every time (`dxf_section_dialog.py:DXFUnitsDialog`, `inspect_dxf` docstring) | — | — |
| T | The native reader sees different geometry from the preflight (parser differential) | `import_dxf_section`: only lines and circular arcs, edge and wire counts must equal the preflight `contour_vertices`, native settings "Join geometry", "Import hidden blocks", "Import layout objects" must be "No", result fully constrained, section contract holds | — | — |
| R | — | — | The original DXF is not kept with the section (not exported in ZIPs, [library ZIP guide](../library-zip.md)) | — |
| I | — | The file is only read; the import runs in a temporary document closed in `finally` | — | — |
| D | Huge DXF | Binary DXF and NUL bytes refused in `_records`; the file is read once through `file_limits.py:read_bounded_bytes` (refused above 64 MiB), and `import_dxf_section` hands `Import.readDXF` a private copy of exactly the checked bytes, so a file swapped after the check is never read by the native reader | The GUI reads the file again after the units dialog: a file swapped in between is checked in full, but takes the unit confirmed for the first one. > Inferred: 64 MiB of text becomes one Python pair per group in `_records`, several times that in memory, in the GUI thread | — |
| E | Malformed input reaches the native DXF reader | `inspect_dxf` preflight rejects every entity but closed flat `LWPOLYLINE`/`POLYLINE`, non-finite numbers and malformed group pairs before `Import.readDXF` runs | The native reader is FreeCAD code (out of scope). > Inferred: `_native_defaults` sets two Draft DXF preferences and restores them in `finally`; if FreeCAD dies inside the reader they stay changed | — |

## B5 — Folder-library registry

| STRIDE | Threat | Mitigation in place (code) | Residual risk | Open question |
|---|---|---|---|---|
| S | A registry entry points at a folder that is not a valid library | Entries are canonical real paths (`_load_registry`, `_save_registry`); registration validates the manifest (`register_folder_library` → `_validate_folder_catalog_data`) | — | — |
| T | A partial write corrupts the registry | `_save_registry` writes a `mkstemp` file, `fsync`, then `os.replace` | — | — |
| R | — | — | — | — |
| I | The list of local library paths leaves the machine | The registry lives in `<user_dir>/.registry/` and is never put in a ZIP ([library ZIP guide](../library-zip.md)) | > Inferred: if `MAXPROFRAME_USER_PROFILES_DIR` ([config](../operations/config.md)) points at a shared folder, the registry and every default library folder are shared with it | Q7 |
| D | A corrupt registry | Writes fail closed: corrupt JSON, bad schema or a too deeply nested file raises `ValueError` in `_load_registry`; only a missing file means "no folders". A file over the size limit or not a regular one counts as corrupt. Reads degrade: listing and lookups use `_read_registry`, which keeps the stock and legacy libraries, reports the problem once in the Report view and in the Library Manager (`get_registry_error`) and leaves the file unchanged | Folder libraries stay hidden until the registry is repaired by hand | — |
| E | — | The registry only lists paths; it is written only by `LibraryManager` | — | — |

## Findings

Security-relevant gaps found while checking the code at `0e7f30c`, and their status (`odd/tasks/library-security.md`):

1. **Name shadowing by a shared folder library** (fixed: qualified names, B2/S): `list_libraries` hid a stock
   catalog whose name a registered folder library took, and the name check (`_check_name_collision`) ran only when
   MaxProFrame itself wrote. A shared `library.json` edited by someone else could replace "IPE" or any stock catalog
   in the profile tool. The same change makes a corrupt registry hide only folder libraries (B5/D).
2. **Untrusted documents loaded by FreeCAD before type checks** (fixed: `section_asset_guard.py`, B3/S and B3/E):
   `get_or_import_section_sketch` and `SectionEditSession.open` opened the shared asset in place, and the thumbnail
   fallback opened a copy a crafted asset could force. An independent verification reproduced code execution and
   four bypasses of a first guard (`odd/tasks/library-security.md` L7), all closed by opening only a repacked copy.
3. **Unbounded reads** (fixed: `file_limits.py` and `section_asset_guard.py`, B2/D, B3/D, B4/D):
   `custom_profile_cards.py:_extract_custom_section_face_from_fcstd` (`archive.read` of `Document.xml` and the
   `.brp`), `dxf_section_import.py:_records` (`read_bytes`) and every `json.load` of a folder `library.json` read whole
   files without a limit.
4. **Local path in shared projects** (fixed: `section_library.py:provenance_of`, B3/I):
   `get_or_import_section_sketch` wrote the canonical library root to `FF_Provenance` of every imported section
   sketch.

Checked again at `c87fbb4f`: the four fixes above are in the code. New, open:

5. **A shared library can win over the stock catalog in scripts and agents** (B2/S): `make_profile` without a
   `material` takes folder libraries first. The profile records the library in `Material`. > Inferred: not
   reproduced; read in `profile_factory.py:_catalog_section` and `library_manager.py:_listing_order`.
6. **Text of a shared catalog reaches an AI agent** (B2/T, Q11): `agent_tools.py:find_profiles` returns library, family and size
   names as they are in the file, so whoever edits a shared `library.json` can write text the agent reads.
   > Inferred: how the agent treats it is outside this repository (MaxFCAgent).
7. **One malformed shared catalog breaks `find_profiles`** (B2/D): the shape is not checked on load
   (reproduced: `get_all_profiles` hands the malformed family over). > Inferred: `find_profiles` then fails; read in
   `profile_factory.py`, not run.
8. **Several sketches in one asset are accepted** (B3/S), although `section_asset_guard.py` describes one per asset.

## Open questions

- Q1. Should a library carry an author or origin, and should MaxProFrame detect a changed catalog or asset (hash,
  signature)? Nothing exists today (`FF_Provenance` hashes the
  library's path, not its content). TBD (owner: sclMAX)
- Q2. Should `_member_name` also refuse Windows reserved names and trailing dots or spaces in directory names, given
  Windows extraction is "not verified"? TBD (owner: sclMAX)
- Q3. Partly answered: `FF_Provenance` now stores a hash of the root ("Reemplazar al usar el sketch (Recomendado)",
  `odd/tasks/library-security.md` S6). Still open: should the hash be salted per machine (a lost salt would stop
  MaxProFrame from recognising sections already imported), and what else a section asset saved by `asset_doc.saveAs`
  reveals? TBD (owner: sclMAX)
- Q4. Answered: 64 MiB per file, the ZIP member limit, "Los mismos del ZIP: 64 MiB por archivo"
  (`odd/tasks/library-security.md` S5): `file_limits.py:MAX_FILE_BYTES`, `section_asset_guard.py:MAX_MEMBER_BYTES`.
- Q5. Answered: yes, see B3/E; assets are checked and repacked before FreeCAD loads them
  (`odd/tasks/library-security.md` S4).
- Q6. Answered: a colliding folder library is shown under a qualified name, "Mostrar las dos con nombre calificado"
  (`odd/tasks/library-security.md` S2).
- Q7. Is pointing `MAXPROFRAME_USER_PROFILES_DIR` at a shared folder supported? TBD (owner: sclMAX)
- Q8. Should folder libraries always show their origin (for example the `[Folder]` tag or the folder name) in the
  Create Profiles material list, so a look-alike name from another script cannot pass for a stock library? TBD
  (owner: sclMAX)
- Q9. Answered: `Document.xml` must be UTF-8 and `GuiDocument.xml` is never copied (`odd/tasks/library-security.md` L16):
  `section_asset_guard.py:_require_utf8`, `read_section_asset`.
- Q10. Should `make_profile` prefer stock libraries, or refuse, when several libraries have the family and size and no
  `material` is given? TBD (owner: sclMAX)
- Q11. Should `find_profiles` mark the origin of each library (stock, user, folder) for agents, and limit the text it
  passes on from shared catalogs? TBD (owner: sclMAX)
