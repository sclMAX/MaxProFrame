---
title: Libraries — states
owner: sclMAX
sources:
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/library_manager_dialog.py
  - freecad/maxproframe/library_archive.py
  - freecad/maxproframe/section_library.py
  - freecad/maxproframe/section_capture.py
  - freecad/maxproframe/section_asset_guard.py
  - freecad/maxproframe/sketch_section_dialog.py
  - freecad/maxproframe/dxf_section_dialog.py
  - freecad/maxproframe/custom_profile_editor.py
verified: 8c47f7fd
status: current
---

# Libraries — states

No entity has a stored status field. The lifecycles below are implied by where a
file lives, the registry, and the manager window's in-memory flags
(`is_dirty`, `_staged_new_assets`, `_staged_deleted_assets`, `_active_edit_session`,
`_dxf_review`). Files and fields: [data](data.md).

## Library

```mermaid
stateDiagram-v2
    state "Stock (read-only)" as Stock
    state "Legacy user file" as Legacy
    state "Registered folder" as Registered
    state "Unregistered folder" as Unregistered
    state "Registered, not listed" as Hidden
    state "Listed, cannot be loaded" as Broken
    [*] --> Stock: shipped in resources/profiles
    [*] --> Registered: New Library, Duplicate, Import ZIP
    Unregistered --> Registered: register_folder_library
    Registered --> Unregistered: unregister_folder_library (files kept)
    Registered --> Registered: save_folder_library
    Registered --> Hidden: folder or manifest missing, or registry damaged
    Hidden --> Registered: folder or registry repaired
    Registered --> Broken: manifest unreadable
    Broken --> Registered: manifest repaired
    Legacy --> Legacy: save_user_library
    Legacy --> [*]: delete_user_library
```

A registered folder whose name is already taken stays Registered, listed under a qualified name with a notice under
the list (`_renamed_library_notice`; the rule is in [data](data.md)).

Duplicating never changes the source: it creates a new Registered folder from
any kind (stock, legacy, folder).

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | Registered | New Library | Name unique; destination empty or absent; no manifest there; registry readable | `LibraryManager.create_folder_library` from `_on_new_library` |
| — | Registered | Duplicate Library | Source found; target not equal to or nested in a folder source; target empty; name unique; target not registered; assets confined and present; weight recalculation succeeds when requested | `LibraryManager.duplicate_library` from `_on_duplicate_library` |
| — | Registered | Import ZIP | Archive passes `_stage`; name unique; destination does not exist | `library_archive.import_library_zip` |
| Unregistered | Registered | Import menu, Register Folder Library | `library.json` present, valid, named; name unique (only checked when not yet registered; re-registering is idempotent) | `LibraryManager.register_folder_library` |
| Registered | Unregistered | Delete button on a `[Folder]` library, confirmed | Registered | `LibraryManager.unregister_folder_library` |
| Registered | Registered | Save | Registry readable; catalog valid; material unchanged; name unique if it changed; asset paths confined | `LibraryManager.save_folder_library` |
| Registered | Hidden | Folder or `library.json` missing, or `library.json` a symlink out of the folder: skipped without a message | — | `LibraryManager._library_listing` |
| Registered | Hidden (all of them) | Registry unreadable, corrupt or over the size limit | Told under the list and once per manager in the Report view; the file is not changed | `LibraryManager._read_registry`, `_report_registry_problem`, `ProfileLibraryManagerDialog._show_library_notices` |
| Registered | Broken | `library.json` malformed, too large or not a regular file | Listed as "Library"; selecting it tells `Error loading library …`, and Create Profile leaves it out | `LibraryManager._extract_library_metadata`, `get_library`, `get_all_profiles` |
| Legacy | Legacy | Save | Registry readable; material unchanged; not a stock name; not a folder library's name, unless it updates the file that already has it | `LibraryManager.save_user_library` |
| Legacy | (deleted) | Delete button, confirmed | Not a registered folder, not stock | `LibraryManager.delete_user_library` |
| Stock | — | Save, delete, add family/size | Refused: buttons disabled (`is_user` false) and `delete_user_library` raises "Cannot delete bundled stock library" | `_on_library_selection_changed`, `is_dirty` setter |

## Manager edit buffer

`ProfileLibraryManagerDialog` holds the selected catalog in `current_lib_data`; nothing is written until Save.

```mermaid
stateDiagram-v2
    state "No library selected" as None
    state Clean
    state Dirty
    state "Unsaved-changes prompt" as Prompt
    [*] --> None
    None --> Clean: library loaded
    Clean --> Dirty: any edit
    Dirty --> Clean: Save succeeds
    Dirty --> Dirty: Save fails
    Dirty --> Prompt: switch, new, import, register, duplicate, delete, close
    Prompt --> Dirty: Cancel, or Save fails
    Prompt --> Clean: Save succeeds, then action runs
    Prompt --> Clean: Discard, then action reloads or closes
    Clean --> Clean: another library loaded
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| None / Clean | Clean | Library item selected | `get_library` succeeds, else previous item is reselected | `_on_library_selection_changed` (sets `is_dirty = False`) |
| Clean | Dirty | Table edit, norm edit, add/delete family or size, card code/weight edit, section added or edited | Library `is_user` (edit buttons disabled otherwise) | `_mark_dirty`, `_on_table_item_changed`, `CustomProfileCard._on_code_changed`, `CustomProfileEditor.accept` |
| Dirty | Clean | Save | `_commit_current_family_edits` passes (unique codes, positive custom weights); folder asset paths valid; backend save succeeds | `_on_save_library` |
| Dirty | Prompt | Library switch, New, Import ZIP, Register, Duplicate, Delete, window close | `is_dirty` | `_prompt_dirty_save` |
| Prompt | — | Export | Only Save or Cancel are offered | `_on_export_library` |
| Prompt | Clean | Discard | The action then reloads (`is_dirty = False` on selection) or closes | `_prompt_dirty_save` ("does not clear self.is_dirty immediately") |

The Save button is enabled only when dirty and the library is `is_user` (`is_dirty` setter).

## Section asset file

```mermaid
stateDiagram-v2
    state "Staged new" as New
    state Published
    state "Staged for deletion" as Doomed
    state Removed
    [*] --> New: save_section_asset (Add or Apply edit)
    New --> Published: Save
    New --> Removed: library switch or window close without Save
    Published --> Doomed: size removed or section replaced
    Doomed --> Removed: Save, no remaining reference
    Doomed --> Published: Save, still referenced
    Doomed --> Published: library switch without Save
    Removed --> [*]
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | New | Add in capture/DXF review; Apply section edit | Section contract holds; code unique | `section_capture.save_section_asset` via `_add_dxf_section`, `SectionEditSession.apply`; tracked in `_staged_new_assets` |
| New | Published | Save | Save succeeds | `_on_save_library` clears `_staged_new_assets` |
| New | Removed | Library switch, window close | Not yet saved | `_cleanup_uncommitted_staged_new_assets` (from `_on_library_selection_changed`, `_cleanup_edit_session_and_staged_assets`) |
| Published | Doomed | Remove Size; section edit applied with a new path | Path confined | `_on_delete_size`, `apply_section_edit` add to `_staged_deleted_assets` |
| Doomed | Removed / Published | Save | Removed only if no size still references the same real file | `section_library.purge_unreferenced_assets` |
| Doomed | Published | Library switch | — | `_on_library_selection_changed` clears `_staged_deleted_assets` |

## Section capture and DXF review

Both reviews are modeless; the manager hides while one is open and is shown again when it finishes.

```mermaid
stateDiagram-v2
    state "No source" as NoSource
    state "Source selected" as Selected
    state "DXF inspected" as Inspected
    state "Units confirmed" as Units
    state "Reviewing fixed sketch" as Reviewing
    state Closed
    [*] --> NoSource: Capture Section
    NoSource --> Selected: sketch picked in list or 3D view
    Selected --> NoSource: sketch deleted or deselected
    Selected --> Closed: Add succeeds
    Selected --> Selected: Add fails, reason in the review
    [*] --> Inspected: Import DXF, inspect_dxf passes
    Inspected --> Units: unit confirmed
    Inspected --> [*]: Cancel
    Units --> Reviewing: import_dxf_section succeeds
    Units --> [*]: import fails, reason in the manager
    Reviewing --> Closed: Add succeeds
    Reviewing --> Reviewing: Add fails, reason in the review
    Reviewing --> Closed: Cancel or review document closed
    NoSource --> Closed: Cancel
    Closed --> [*]
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | NoSource | Capture Section button | Folder library, no active section edit | `_on_capture_section`, `SketchSectionReview.__init__` |
| NoSource | Selected | Selection observer or combo | Object is a `Sketcher::SketchObject` | `SketchSectionReview._set_source`, `addSelection`, `_combo_changed` |
| Selected | NoSource | Sketch vanished | `_resolve` fails | `SketchSectionReview.check_document` |
| — | Inspected | Import DXF, file chosen | Folder library, no active edit session | `_on_import_dxf`, `inspect_dxf` |
| Inspected | Units | OK | A unit is selected (OK disabled otherwise) | `DXFUnitsDialog._update_confirmation` |
| Units | Reviewing | Native import | Library unchanged and window open during the modal dialog | `_on_import_dxf`, `import_dxf_section` |
| Selected / Reviewing | Closed | Add as Custom | Code non-empty and unique; current edits commit cleanly (dry run); section contract; asset published | `_add_dxf_section` then `review.accept()` |
| Reviewing | Closed | Cancel; `DXFReview` document closed | — | `DXFSectionReview.check_document`, `_finish_dxf_review` (closes the review document) |

## Custom profile edit session

```mermaid
stateDiagram-v2
    state "Properties dialog" as Props
    state "Editing in Sketcher" as Sketch
    state "Discard question" as Ask
    state Applied
    state Cancelled
    [*] --> Props: card edit button
    Props --> Applied: Accept (code, description, weight)
    Props --> Cancelled: Cancel
    Props --> Sketch: Edit Section, session opened
    Sketch --> Applied: OK, apply_section_edit succeeds
    Sketch --> Sketch: OK, apply fails
    Sketch --> Ask: sketch edit ended without OK
    Ask --> Sketch: Cancel, edit re-entered
    Ask --> Cancelled: Discard
    Sketch --> Cancelled: working document closed or target row gone
    Applied --> [*]
    Cancelled --> [*]
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| Props | Sketch | Edit Section | Folder library with `asset_path`; asset path confined; asset accepted by `section_asset_guard.py`; working copy `Edit_<code>_<id>` opened; Sketcher edit verified | `CustomProfileEditor.start_geometry`, `_on_edit_section(force_gui=True)`, `SectionEditSession.open` |
| Sketch | Applied | OK | Same library, family and row; sketch solves; section contract | `CustomProfileEditor.accept`, `apply_section_edit`, `SectionEditSession.apply` |
| Sketch | Ask | Sketch edit left | `getInEdit()` is None | `CustomProfileEditor.check_geometry` |
| Sketch | Cancelled | Working document closed, library/family switched, row removed | `_valid_target` false | `CustomProfileEditor.check_geometry`, `reject`, `_finish` |

The working document is always closed at the end (`SectionEditSession.close`); the published asset is never edited in place.

## Findings

1. **Export offered for legacy libraries, refused by the backend.** `_on_library_selection_changed` enables `btn_export_lib` for every `is_user` library, but `library_archive.export_library_zip` raises "Only registered custom folder libraries can be exported." for a `[User]` JSON library.
2. **A partly failed Save can later delete referenced assets.** In `_on_save_library`, `save_folder_library` writes the manifest first; if `purge_unreferenced_assets` then raises `OSError`, `is_dirty` stays true and `_staged_new_assets` is not cleared. A following Discard (switch or close) runs `_cleanup_uncommitted_staged_new_assets`, which deletes new assets the saved manifest already references.
   > Inferred: read from the code path, not reproduced.
3. **Dead discard branch in `SectionEditSession.close`.** `SectionEditSession.apply` sets `staged_asset_path` and `is_committed = True` together, so `close(discard_uncommitted=True)` never deletes anything; unsaved assets are actually removed by the manager (`_cleanup_uncommitted_staged_new_assets`).
4. **Registered folders can vanish from the list silently.** `LibraryManager._library_listing` skips a registered folder whose directory or `library.json` is missing, or whose `library.json` is a symlink out of the folder; no message is shown and the registry keeps the entry. (A folder whose name collides with another library is no longer hidden: it is listed under a qualified name, see [data](data.md). An unreadable `library.json` is listed as "Library", without its folder name unless a second one needs it; the tooltip has the path.)
5. **Legacy saves are less durable than folder saves.** `save_user_library` writes `<file>.tmp.<pid>` without `fsync` and mutates the caller's dict, whereas `save_folder_library` uses `mkstemp`, `fsync` and a deep copy.
6. **Hidden manager buttons.** `_update_section_buttons` never shows `btn_edit_section` or `btn_apply_edit`; section editing is reachable only through the card's `CustomProfileEditor`.
7. **Saving a legacy library can write a second file.** `save_user_library` writes `<slug of the name>.json`, whatever file the library came from. A library named "My Lib" in `a.json` is saved to `my_lib.json`; both are then listed as "My Lib", and a lookup by name gives the first file, the old one, so the edit seems lost. (Reproduced with `LibraryManager` alone.) `list_libraries` says its names are unique; two legacy files with one name break that.
8. **Deleting a legacy library can delete another one.** `delete_user_library` removes the first file, in directory order, whose library name or file name matches: deleting "foo" removes `foo.json` even when that file holds "Bar" and "foo" is in another file. (Reproduced with `LibraryManager` alone.)
9. **A renamed library cannot be exchanged by ZIP.** `export_library_zip` writes the manifest's own name, not the qualified one, and `import_library_zip` refuses a name in use: a folder library named "Metal" exports, but no installation with the stock "Metal" imports it. Duplicating it under another name first avoids this.
   > Inferred: read from the code path, not reproduced.
10. **Registering a renamed library again selects another one.** For a folder already registered, `register_folder_library` returns the manifest's name, not the listed one, and `_on_register_folder_library` selects the library with that name, which is the one that kept it.
    > Inferred: the returned name was reproduced, the selection only read.
11. **An asset with several sketches is accepted, and not always read the same way.** `section_asset_guard.py:_check_document` allows any number of `Sketcher::SketchObject` (reproduced), although its docstring speaks of one sketch per asset. Import and weight take the catalog's `object_name`; `SectionEditSession.open` takes the first sketch. MaxProFrame itself writes only one.
12. **A manifest without `_metadata` is refused with a poor message.** `_validate_folder_catalog_data` accepts it, and `register_folder_library` then fails with `KeyError`, so the manager shows `Could not register folder library: '_metadata'`.
