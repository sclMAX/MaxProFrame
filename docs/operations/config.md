---
title: Configuration
owner: sclMAX
sources:
  - freecad/maxproframe/ff_tools.py
  - freecad/maxproframe/create_*_tool.py
  - freecad/maxproframe/populate_ids_tool.py
  - freecad/maxproframe/parametric_line_panel.py
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/library_manager_dialog.py
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/drill_hole.py
  - freecad/maxproframe/dxf_section_import.py
  - freecad/maxproframe/section_asset_guard.py
  - freecad/maxproframe/utilities.py
  - ci/*.py
  - ci/run-tests.FCMacro
  - tools/*.py
  - .github/workflows/**
  - tests/test_agent_tools.py
verified: b6263bd7
status: current
---

# Configuration

MaxProFrame has no configuration file and no feature flags. It keeps the values last used in its panels as FreeCAD
user parameters, reads two environment variables at run time, and finds libraries on disk. None of these holds a
secret. The test and CI scripts read further environment variables, listed at the end.

## Preference group

Every MaxProFrame preference lives in one FreeCAD parameter group, opened by `ff_tools.py:get_param_group`:

| Group | Constant | Role |
|---|---|---|
| `User parameter:BaseApp/Preferences/Mod/MaxProFrame` | `ff_tools.py:PREFERENCES_PATH` | Current group (since 1.17.1). |
| `User parameter:BaseApp/Preferences/MaxProFrame` | `ff_tools.py:LEGACY_PREFERENCES_PATH` | Group of releases up to 1.16.1; read once, never written or deleted. |
| `MigratedFromLegacyPath` (Boolean, in the current group) | `ff_tools.py:LEGACY_MIGRATION_MARKER` | Set to true after the one-time copy. |

Migration (`ff_tools.py:_migrate_legacy_preferences`, run on the first `get_param_group` call of a session): if the
marker is not set and the legacy group exists, every parameter and subgroup the new group does not have is copied
(values already set in the new group win), then the marker is set. A failure prints
`MaxProFrame: could not migrate the legacy preferences: …` and the copy is retried next session. FreeCAD stores the
group in the user's `user.cfg`; there is no MaxProFrame preferences page, so these keys change only through the panels
(or **Tools → Edit parameters**). The script and agent functions take every value as an argument and do not read these
keys, except the bar length a [Folded Bar](#output) warns against: `make_bom`'s stock length and kerf, for example,
are the defaults of the function, not the last ones used in the panel.

> Inferred: the `writable` argument of `get_param_group` has no effect today; both calls return the same group.

Defaults below are the second argument of the `Get…` call. "Last used" means the panel writes the value back when the
user confirms it, and the next panel starts from it.

### Create Profile (`create_profiles_tool.py`)

Written on OK by `CreateProfileTaskPanel.accept`, unless there is nothing to make; read by
`BaseProfileTaskPanel.initialize_ui` only when the group is not empty and, for the Boolean keys, only when the
key exists (`execute_if_has_bool`), so the form's own defaults apply until the first OK.

| Key | Type | Default | Effect |
|---|---|---|---|
| `Default Profile Material`, `Default Profile Family`, `Default Profile Size` | String | form default | Library material, family and size preselected. |
| `Default Sketch in Name`, `Default Family in Name`, `Default Size in Name`, `Default Prefix Profile in Name` | Boolean | form default | Parts of the generated profile name. |
| `Default Make Fillet`, `Default Mirror Horizontally`, `Default Mirror Vertically`, `Default Pre Extend`, `Default Centered Bevel` | Boolean | form default | The matching check boxes. |
| `Default One Piece` | Boolean | true | **Curved path**: tangent straight edges and arcs as one bent piece (true) or one piece per edge (false). Read in `_piece_mode_row`, also when the group is empty. |
| `Default Profiles In Part` | Boolean | form default | New profiles in a Part (true) or in place (false). |
| `Default AnchorX`, `Default AnchorY` | Integer | 1 (clamped to 0–2) | Anchor cell of the section. |
| `Default Width Centered`, `Default Height Centered` | Boolean | false | Legacy anchor keys; read only when `Default AnchorX` is absent. |
| `Default RotationAngle` | String | `"0"` | Section rotation (`0`, `90`, `180`, `270`). |
| `Default Reverse Attachement` | Boolean | — | Obsolete; removed (`RemBool`) on every OK. |

### Cuts and holes: auto preview and last values

| Key | Type | Default | Effect | Read and written in |
|---|---|---|---|---|
| `Miter Auto Preview` | Boolean | true | End Miter previews on every change. | `create_end_miter_tool.py:AUTO_PREVIEW_PARAM` |
| `Extend Cut Auto Preview` | Boolean | true | Extend / Cut previews on every change. | `create_extend_cut_tool.py` (`auto_preview_param`) |
| `Notch Auto Preview` | Boolean | false ("a notch is a heavy boolean") | Notch previews on every change. | `create_notch_tool.py` |
| `Drill Hole Auto Preview` | Boolean | true | Drill Hole previews on every change. | `create_drill_hole_tool.py` |
| `Drill Hole Diameter` | Float (mm) | 10.0 (`drill_hole.py:DEFAULT_DIAMETER`) | Diameter of a new Drill Hole. | `create_drill_hole_tool.py` |
| `Profile Pattern Auto Preview` | Boolean | true | Profile Pattern previews on every change. | `create_profile_pattern_tool.py` |
| `Folded Bar Auto Preview` | Boolean | true | Folded Bar previews on every change. | `create_folded_bar_tool.py:AUTO_PREVIEW_PARAM` |

### Folded corners (`create_folded_bar_tool.py:LAST_VALUE_PARAMS`)

Read by `last_values`, written by `remember_values`; the defaults are `FIRST_VALUES`.

| Key | Type | Default |
|---|---|---|
| `Folded Corner Outer Radius` | Float (mm) | 10.0 |
| `Folded Corner Clearance` | Float (mm) | 0.5 |
| `Folded Corner Key` | Boolean | true |
| `Folded Corner Key Diameter` | Float (mm) | 0.0 (default key size) |
| `Folded Corner K-Factor` | Float | 0.0 (automatic) |
| `Folded Corner Joint` | String | `Miter` (`unfolded_geometry.py:MITER`); an unknown value falls back to it |
| `Folded Corner Step Depth` | Float (mm) | 0.0 (automatic) |
| `Folded Corner Step Flip` | Boolean | false |
| `Folded Corner Tangent Hinge` | Boolean | false |

The bar's overlay reads FreeCAD's own `User parameter:BaseApp/Preferences/View` `SelectionColor` (Unsigned, default
`0x1CAD1C00`, `create_folded_bar_tool.py:VIEW_PARAMS`); MaxProFrame never writes it.

### Interlock (`create_interlock_tool.py`)

`Interlock Kind` (String, default `Fingers`; an unknown value falls back to it) is the kind last kept. Per kind,
`LAST_VALUE_PARAMS` lists the keys read by `last_values` and written by `remember_values`; defaults are `FIRST_VALUES`.

| Kind | Keys (type) | Defaults |
|---|---|---|
| Fingers | `Interlock Count` (Int), `Interlock Finger Width`, `Interlock Tip Size`, `Interlock Depth`, `Interlock Clearance` (Float), `Interlock Tip` (String), `Interlock Flip` (Bool) | 3, 0.0, 0.0, 0.0, 0.5, `Square`, false |
| Tabs | `Interlock Tabs Count` (Int), `Interlock Tabs Width`, `Interlock Tabs Tip Size`, `Interlock Tabs Length`, `Interlock Tabs Clearance` (Float), `Interlock Tabs Tip` (String) | `interlock_geometry.py:TabSettings()` defaults |

### Parametric Line (`parametric_line_panel.py`)

Read by `remembered_values`, written by `_remember` when a new-line panel (not an edit) is accepted or continued.

| Key | Type | Default |
|---|---|---|
| `Parametric Line Direction` | String | `-Z` (`DEFAULT_DIRECTION`); values outside the axes, `Custom` and `Angle` fall back |
| `Parametric Line Custom X`, `… Y`, `… Z` | Float | 0, 0, -1 (`DEFAULT_CUSTOM`) |
| `Parametric Line Length` | Float (mm) | 100.0 (`parametric_line.py:DEFAULT_LENGTH`); non-positive falls back |
| `Parametric Line Plane` | String | `XY` (`DEFAULT_PLANE`) |
| `Parametric Line Angle` | Float (degrees) | 0.0 |

### Output

| Key | Type | Default | Effect | Read and written in |
|---|---|---|---|---|
| `Allow Duplicating IDs`, `Group IDs`, `Include Count`, `Keep Existing IDs` | Boolean | false | Populate IDs options. | `populate_ids_tool.py` |
| `IDs numbering type`, `IDs numbering scheme` | Integer | 0 | Combo box indexes. | `populate_ids_tool.py` |
| `First Number ID` | Integer | 1 | First numeric ID. | `populate_ids_tool.py` |
| `First Letter ID` | String | `A` | First letter ID. | `populate_ids_tool.py` |
| `Profiles Prefix`, `Links Prefix` | String | `""` | ID prefixes. | `populate_ids_tool.py` |
| `Full Parent Path`, `Include Links in BOM`, `Group BOM Items by Material/Size/Family`, `Generate Cut List` | Boolean | false | BOM options. | `create_bom_tool.py` |
| `Stock Length` | Float (mm) | 6000.0 | Bar length the cut list fits pieces in; also the length a Folded Bar warns against. | `create_bom_tool.py`; read by `folded_bar.py:stock_length` |
| `Kerf` | Float (mm) | 1.0 | Saw kerf of the cut list. | `create_bom_tool.py` |

### Library manager window (`library_manager_dialog.py`)

| Key | Type | Default | Effect |
|---|---|---|---|
| `LibraryManagerGeometry` | String (hex of `saveGeometry`) | `""` | Window size and position, restored on open. |
| `LibraryManagerSplitterState` | String (hex of `saveState`) | `""` | Splitter sizes. |

### FreeCAD's Draft DXF settings (temporary)

`dxf_section_import.py:_native_defaults` sets `User parameter:BaseApp/Preferences/Mod/Draft` `DxfImportMode` = 2
(Int) and `dxfUseLegacyImporter` = false (Bool) for the duration of one DXF section import, then restores the
original values and types, and removes the `Draft` group again if it did not exist.

## Files on disk

| Location | Default | Effect | Read in |
|---|---|---|---|
| User profile libraries | `<FreeCAD user data>/MaxProFrame/profiles` (`FreeCAD.getUserAppDataDir()`); outside FreeCAD `$XDG_DATA_HOME` or `~/.local/share` + `FreeCAD/MaxProFrame/profiles` | Personal libraries | `library_manager.py:get_default_user_profiles_dir` |
| Folder library registry | `<user profiles dir>/.registry/folders.json` | Registered folder libraries | `library_manager.py:LibraryManager.__init__` |
| System libraries | `freecad/maxproframe/resources/profiles/*.json` (read-only) | Metal, Metal US, Wood, Aluminium Extrusion | `library_manager.py:get_default_stock_profiles_dir` |
| TechDraw PDF export folder | Chosen in a dialog; `FreeCAD.getUserAppDataDir()` for an unsaved document | Where **Export TechDraw** writes PDFs | `utilities.py:ExportTechDrawCommand.Activated` |
| Checked copies of imported files | `mpf-section-asset-*`, `mpf-dxf-*`, and `ff_recalc_inspect_*` and `ff_thumb_inspect_*` for weights and thumbnails, in the system temporary directory, removed after use | What FreeCAD opens instead of a library section or a DXF file | `section_asset_guard.py:repacked_section_asset`, `dxf_section_import.py:import_dxf_section` |

Library formats are documented in [libraries](../features/libraries/README.md) and
[folder-libraries.md](../folder-libraries.md).

## Environment variables

| Variable | Default | Effect | Required in | Secret? | Read in |
|---|---|---|---|---|---|
| `MAXPROFRAME_USER_PROFILES_DIR` | unset | Overrides the user profile libraries folder. Set by `ci/run_tests.py` to an isolated folder and by tests. | none (tests) | no | `library_manager.py:get_default_user_profiles_dir` |
| `XDG_DATA_HOME` | `~/.local/share` | Base of the fallback libraries folder when `FreeCAD` cannot be imported. | none | no | same |

Test and CI scripts only:

| Variable | Set by | Effect | Read in |
|---|---|---|---|
| `FF_ROOT`, `FF_REPORTS` | `ci/run_tests.py` | Repository root and reports folder | `ci/run-tests.FCMacro` |
| `FF_TARGET` | `ci/run_tests.py --target` | Target whose versions are checked (default `stable`) | `ci/run-tests.FCMacro` |
| `FF_TEST`, `FF_SHARD`, `FF_SHUFFLE_SEED` | `--test` or `--affected`, `--shard`, `--shuffle-seed` | Test selection (selectors separated by commas), shard, order. An inherited value is dropped when the option is not given. | `ci/run-tests.FCMacro` |
| `FF_NATIVE_DIAGNOSTICS` | `--native-diagnostics` (`"1"`) | Manual stable-only native evidence | `ci/run-tests.FCMacro` |
| `FF_NATIVE_CONFIG` | `ci/native_diagnostics.py` | gdb driver configuration file | `ci/gdb_driver.py` |
| `HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_CACHE_HOME`, `TMPDIR`, `FREECAD_USER_HOME`, `QT_QPA_PLATFORM`, `FREECAD_QT_QPA_PLATFORM` | `ci/run_tests.py` | Isolated FreeCAD profile, offscreen Qt | FreeCAD |
| `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `TEMP`, `TMP` | `ci/run_tests.py:windows_profile_env`, on Windows only | The same isolation on Windows | FreeCAD |
| `PREFIX`, `PYTHONHOME`, `PATH_TO_FREECAD_LIBDIR`, `SSL_CERT_FILE`, `GIT_SSL_CAINFO`, `FONTCONFIG_FILE`, `FONTCONFIG_PATH` | `ci/run_tests.py`, for an extracted AppImage | What the AppImage's own `AppRun` would set | FreeCAD |
| `MAXFCAGENT_CHECKOUT` | The developer | MaxFCAgent checkout for the optional discovery test (default: `MaxFCAgent` beside this checkout; skipped without it) | `tests/test_agent_tools.py:MaxFCAgentDiscoveryTest` |
| `HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_CACHE_HOME`, `FREECAD_USER_HOME`, `FREECAD_USER_DATA`, `FREECAD_USER_TEMP`, `TMPDIR` | `tools/freecad-test.py` | Per-version isolated profile under `.freecad-test/` | FreeCAD |
| `GITHUB_EVENT_NAME`, `GITHUB_EVENT_PATH`, `INPUT_BASE_REF`, `GITHUB_OUTPUT` | GitHub Actions | Change planning (`INPUT_BASE_REF` default `HEAD^`) | `ci/changed_files.py` |
| `GITHUB_TOKEN` | `weekly-bump.yml` job `detect` (`github.token`) | GitHub releases API | `ci/bump_weekly.py:fetch_releases` |
| `GH_TOKEN` | `weekly-bump.yml` job `open-pr` (`github.token`) | Lists and opens the bump pull request | `gh` |
| `GITHUB_STEP_SUMMARY` | GitHub Actions | Crash summary output | `ci/crash_diagnosis.py` |
| `MPF_README_CAPTURE_ROOT`, `MPF_README_CAPTURE_OUT` | `tools/capture_readme_dialogs.py` | README screenshot capture, offscreen | same |
| `MPF_README_SCENES_ROOT`, `MPF_README_SCENES_OUT`, `MPF_README_SCENES_ONLY`, `MPF_README_SCENES_ARMCHAIR`, `DISPLAY` | `tools/capture_readme_scenes.py` (`ONLY` from `--only`, `ARMCHAIR` from `--armchair`); `DISPLAY` by the desktop | README 3D and drawing screenshots (needs a display): the scenes to capture, and a copy of the armchair document of `hero.png` | same |
| `MPF_DEMO_ROOT`, `MPF_DEMO_FRAMES`, `DISPLAY` | `tools/record_demo_video.py` | Demo video recording (needs a display) | same |

The token GitHub gives the job (`GITHUB_TOKEN`, `GH_TOKEN`) is the only secret, and only in the weekly bump
workflow; CI tests run without secrets ([CI policy S6](../ci.md#policy-summary)).

## Open questions

- Should MaxProFrame offer a preferences page, or a way to reset its remembered values? (owner: sclMAX)
- When can the legacy group `Preferences/MaxProFrame` stop being read? (owner: sclMAX)
