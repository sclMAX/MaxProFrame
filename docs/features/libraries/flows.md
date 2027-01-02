---
title: Libraries — flows
owner: sclMAX
sources:
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/library_manager_dialog.py
  - freecad/maxproframe/library_archive.py
  - freecad/maxproframe/section_library.py
  - freecad/maxproframe/section_capture.py
  - freecad/maxproframe/section_asset_guard.py
  - freecad/maxproframe/custom_profile_cards.py
  - freecad/maxproframe/custom_profile_editor.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/sketch_section_dialog.py
  - freecad/maxproframe/dxf_section_import.py
  - freecad/maxproframe/dxf_section_dialog.py
  - freecad/maxproframe/create_profiles_tool.py
verified: a65d5221
status: current
---

# Libraries — flows

Everything runs synchronously in FreeCAD's GUI thread; there are no retries.
Failures leave the previous state in place, and their reason ("Could not …: <reason>") is told
where the user is looking, not in a box (`library_manager_dialog.py:ProfileLibraryManagerDialog._tell`): in the status
line of the manager, or in the Edit Profile window while it is up; the capture and DXF reviews show it in their own
text. It is also written to the Report view (`error_messages.py:tell`). A box opens only to ask (unsaved changes,
deletions, discarding an edit) and when a section edit is closed because its row is gone
(`apply_section_edit`). The channels and messages are in the [error catalog](../../operations/errors.md). The checks named here are listed in one table in
[README — where untrusted input is validated](README.md#where-untrusted-input-is-validated);
the states they move between are in [states](states.md).

## Open the manager and save

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as ManageProfileLibrariesCommand
    participant D as ProfileLibraryManagerDialog
    participant M as LibraryManager
    participant FS as Library files
    U->>C: Manage Profile Libraries
    alt a live manager exists on the main window
        C->>D: show and raise existing window
    else
        C->>D: new dialog, restore geometry preferences, show
        Note over D: reads the libraries after its first paint (load_when_shown)
        D->>M: list_libraries()
        M->>FS: read user dir, stock dir, registry, registered folders
        M-->>D: libraries, a taken name qualified as name (folder)
        D-->>U: list tagged System, Folder, User
        opt registry damaged or a library renamed
            D-->>U: notice under the list
        end
    end
    U->>D: select library
    D->>M: get_library(name)
    alt load fails
        D-->>U: reason in the status line, previous selection restored
    else
        M-->>D: catalog, buffer Clean
    end
    U->>D: edit sizes and families (buffer Dirty)
    U->>D: Save Changes
    D->>D: _commit_current_family_edits (unique codes, custom weight > 0)
    alt folder library
        D->>D: resolve_and_validate_asset_path for every asset and staged deletion
        D->>M: save_folder_library(folder, data)
        M->>M: validate shape, material immutable, name unique
        M->>FS: mkstemp, fsync, os.replace library.json
        D->>FS: purge_unreferenced_assets(staged deletions)
    else legacy user library
        D->>M: save_user_library(name, data)
        M->>FS: write tmp file, os.replace slug.json
    end
    alt any step raises
        D-->>U: "Error saving library", stays Dirty
    else
        D-->>U: "saved successfully", Clean
    end
```

Closing the window with unsaved changes asks Save / Discard / Cancel
(`ProfileLibraryManagerDialog.done` → `_prompt_dirty_save(closing=True)`); on close
the geometry is saved and unsaved new section files are deleted
(`_cleanup_edit_session_and_staged_assets`).

## Duplicate a stock library

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant D as ProfileLibraryManagerDialog
    participant N as NewLibraryDialog
    participant M as LibraryManager
    participant FS as Library files
    U->>D: Duplicate on a System library
    D->>D: _prompt_dirty_save
    D->>N: default name source plus Custom, source material, recalc checked
    N-->>D: name, material, density, recalc, destination (default user_dir/slug)
    D->>M: duplicate_library(source, name, ..., target_folder_path)
    M->>M: target not identical, target empty, name unique, not registered
    M->>FS: read source catalog, portable asset paths, validate
    M->>M: set name, cloned_from, material, density, is_folder
    M->>FS: create target folder, copy declared assets (none for stock)
    opt recalculate weights
        M->>M: calculate_linear_weight per size
    end
    alt unsupported family or any error
        M->>FS: rollback created files and folders
        M-->>D: ValueError or OSError
        D-->>U: "Could not duplicate library"
    else
        M->>FS: write library.json (mkstemp, os.replace)
        M->>M: register_folder_library(target)
        D->>M: list_libraries, select new library
        D-->>U: "Library duplicated as ..."
    end
```

Recalculation raises "Cannot recalculate weights for unsupported complex families: …"
for families `calculate_linear_weight` does not handle (T-Slot, V-Slot, so the bundled
aluminium catalog); for a folder source the text starts "Cannot recalculate weights for: …". It names the first three
sizes, with the guard's reason when a section was refused or cannot be read. The user can retry without recalculation;
the sections are then copied without being checked.

## Export a library as ZIP

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant D as ProfileLibraryManagerDialog
    participant A as library_archive
    participant FS as Library folder
    participant T as Temp file in output dir
    U->>D: Export Library
    opt buffer Dirty
        D-->>U: save first? Save or Cancel
    end
    U->>D: choose output (".zip" appended if missing)
    D->>A: export_library_zip(name, path)
    A->>A: registered folder? output outside folder? output absent?
    A->>FS: read library.json, drop cloned_from, portable paths
    A->>A: _catalog: shape, no absolute paths, assets confined and .fcstd
    A->>FS: refuse symlinked asset paths, require asset files
    A->>T: write ZIP (deflated)
    A->>A: re-read it with _stage into a scratch dir
    alt any check fails
        A->>T: unlink
        A-->>D: error
        D-->>U: "Could not export library"
    else
        A->>FS: os.link(temp, output), or exclusive copy if links unsupported
        A->>T: unlink
        D-->>U: "exported successfully"
    end
```

The output is never overwritten: an existing path raises `FileExistsError`. If the
exclusive-copy fallback fails midway, the partial output is kept on purpose (comment in `export_library_zip`).

## Import a library ZIP

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant D as ProfileLibraryManagerDialog
    participant A as library_archive
    participant S as Scratch dir
    participant M as LibraryManager
    participant FS as Destination folder
    U->>D: Import Library, Import ZIP
    D->>D: _prompt_dirty_save
    U->>D: pick file
    D->>A: import_library_zip(path)
    A->>M: _load_registry (fail closed)
    A->>A: zipfile.ZipFile(path)
    A->>A: _index: names, member kinds, count and size limits
    A->>S: stream library.json, validate catalog
    A->>A: members equal library.json plus declared assets
    A->>S: stream assets (exclusive create, byte limits)
    A->>M: _check_name_collision(name)
    alt invalid archive or name collision
        A-->>D: ValueError or BadZipFile
        D-->>U: "Could not import library: ..."
    else destination exists
        A-->>D: FileExistsError
        D-->>U: "Could not import library: ..."
    else
        A->>FS: mkdir destination (default user_dir/slug), copy staged files
        A->>M: register_folder_library(destination)
        alt registration fails
            A->>FS: rmtree destination
            D-->>U: "Could not import library: ..."
        else
            D-->>U: "imported successfully", library selected
        end
    end
```

The scratch directory is a `TemporaryDirectory`, removed in every case. No `.FCStd`
is opened during import ("Native sketches are never opened here", module docstring), nor is its content checked:
a section is checked when it is used, as follows.

## Use a section file

The four places that need the sketch of a section file go through `section_asset_guard.py`: importing it into a
project (`get_or_import_section_sketch`), editing it (`SectionEditSession.open`), weighing it for a duplicate
(`recalculate_custom_profile_weight`) and drawing a thumbnail (`render_custom_section_thumbnail`).

```mermaid
sequenceDiagram
    autonumber
    participant C as Caller
    participant G as section_asset_guard
    participant FS as Library folder
    participant T as Private temp folder
    participant F as FreeCAD
    C->>C: resolve_and_validate_asset_path
    C->>G: check the asset
    G->>FS: read the ZIP without FreeCAD
    alt file or ZIP directory cannot be read
        G-->>C: SectionAssetUnreadable
    else a check fails
        G-->>C: SectionAssetRefused, file name and reason
    else accepted
        G->>T: write Document.xml and the members it names
        C->>F: App.openDocument(copy)
        F-->>C: sketch, copied or measured
        C->>F: close the document
        C->>T: delete the folder
    end
```

An import first looks for the section in the project and reuses it without reading the file. If the user has the
library file itself open in FreeCAD, the import takes the sketch from that document, without the guard. A thumbnail
needs FreeCAD only when the stored shape of a checked asset gives no face.

| Caller | What a refused or unreadable section shows |
|---|---|
| Thumbnail | "No Preview" and a Report view warning. A refusal is remembered until the file changes or the window closes; an unreadable file is tried again each time and reported once per session (`_reported_unreadable`). |
| Create Profile | OK tells `Failed to create profile: …`. The live preview says nothing in the panel until an OK has failed: its exception reaches the Report view as a traceback (`create_profiles_tool.py:CreateProfileTaskPanel.proceed`; `tests/test_unreadable_section_assets.py`). |
| Edit Section | `Failed to open section for editing: …` in the Edit Profile window. |
| Duplicate, recalculating weights | The duplicate is refused; the message names the sizes. |

## Capture a sketch section

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant D as ProfileLibraryManagerDialog
    participant R as SketchSectionReview
    participant SC as section_capture
    participant TD as Temp doc SectionAsset
    participant FS as Folder sections dir
    U->>D: Capture Section (folder library, Custom Profile family)
    D->>R: open modeless review, hide manager
    U->>R: pick sketch in list or click it in 3D view
    R->>R: code defaults to sketch label
    U->>R: Add as Custom
    R->>D: _add_dxf_section(code)
    D->>D: code non-empty and unique, dry-run commit
    D->>D: build_custom_section_face, compute_sketch_dimensions_and_weight
    D->>SC: save_section_asset(folder, sketch, code)
    SC->>TD: capture_section_sketch (copy, freeze expressions, verify area and bounds)
    SC->>FS: saveAs in sections/.workspace_x, then os.replace to sec_hex.FCStd
    alt any check fails
        SC-->>D: ValueError
        D-->>U: "Could not add section" in the review, which stays open
    else
        D->>D: stage new asset, add Custom Profile row, buffer Dirty
        D->>R: accept
        R->>R: restore cameras and active document
        D-->>U: manager shown, Save publishes the row
    end
```

The user's sketch and document are never changed (`capture_section_sketch` docstring;
`SketchSectionReview` "never owns a document").

## Import a DXF section

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant D as ProfileLibraryManagerDialog
    participant X as dxf_section_import
    participant UD as DXFUnitsDialog
    participant RD as Doc DXFReview
    participant RV as DXFSectionReview
    U->>D: Import DXF (folder library, no active section edit)
    U->>D: pick .dxf file
    D->>X: inspect_dxf(path)
    alt over 64 MiB, binary, malformed, 3D, open or unsupported entities
        X-->>D: ValueError
        D-->>U: "Could not import DXF: ..."
    else
        X-->>D: insunits, unit_mm, contour vertex counts
        D->>UD: show declared units
        U->>UD: confirm or override unit
        D->>RD: App.newDocument
        D->>X: import_dxf_section(path, doc, unit)
        X->>X: read the file again, same checks, private copy of those bytes
        X->>X: Import.readDXF(copy) in temp doc, Draft keys set then restored
        X->>X: compare edges and wires, scale, center, fixed sketch, contract
        alt import fails
            X-->>D: ValueError
            D->>RD: close document
            D-->>U: "Could not import DXF: ..."
        else
            D->>RV: open review, hide manager
            U->>RV: code, optional description, Add as Custom
            RV->>D: _add_dxf_section(code) as in sketch capture
            D->>RD: close review document
            D-->>U: manager shown, row staged, Save publishes it
        end
    end
```

The file is read twice, before and after the units dialog. If it changed in between, the second content is checked in
full and imported with the unit the user confirmed for the first.

Cancelling the units dialog returns without creating any document. Closing the
`DXFReview` document while the review is open rejects the review (`DXFSectionReview.check_document`, 200 ms timer).
