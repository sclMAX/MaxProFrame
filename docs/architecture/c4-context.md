---
title: System context and containers (C4 levels 1 and 2)
owner: sclMAX
sources:
  - package.xml
  - pyproject.toml
  - freecad/maxproframe/init.py
  - freecad/maxproframe/init_gui.py
  - freecad/maxproframe/__init__.py
  - freecad/maxproframe/ff_tools.py
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/dxf_section_import.py
  - freecad/maxproframe/utilities.py
  - freecad/maxproframe/resources/**
verified: 0e7f30c
status: current
---

# System context

MaxProFrame is a FreeCAD workbench for structural frames, weldments and profile work: the user draws a skeleton with
sketches or lines, places standard or custom profiles on its edges, miters and trims the joints, and gets a BOM and a
cut list with real cutting angles (`README.md`, `package.xml:<description>`). It is a Python add-on that runs inside
the FreeCAD process; it has no server, no network calls and no data store of its own beyond FreeCAD documents, FreeCAD
preferences and library folders on disk. Terms such as profile, folded bar or folder library are defined in the
[glossary](../glossary.md).

```mermaid
flowchart LR
    user(["FreeCAD user<br/>Metal workshops, makers, engineers"])
    subgraph host["FreeCAD host application (1.1.4 or newer)"]
        mpf["<b>MaxProFrame workbench</b><br/>freecad.maxproframe"]
        sketcher["Sketcher"]
        part["Part / PartDesign"]
        techdraw["TechDraw"]
        sheet["Spreadsheet"]
        draft["Draft / Import<br/>(DXF reader, fillets)"]
        prefs[("User parameters<br/>Preferences/Mod/MaxProFrame")]
        fcstd[(".FCStd documents")]
    end
    addonmgr["Addon Manager<br/>(FreeCAD)"]
    github["GitHub sclMAX/MaxProFrame<br/>release branch, issues"]
    libs[("Folder libraries on disk<br/>library.json + section .FCStd")]
    zip[/"Library ZIP, DXF files"/]
    user -->|"Commands, task panels"| mpf
    mpf --> sketcher
    mpf --> part
    mpf --> techdraw
    mpf --> sheet
    mpf --> draft
    mpf --> prefs
    mpf -->|"FeaturePython objects"| fcstd
    mpf -->|"Read, write, register"| libs
    user -->|"Import, export"| zip
    zip --> mpf
    addonmgr -->|"git clone of release"| github
    addonmgr -->|"Installs into Mod/"| mpf
```

| Actor or system | Role | Integration | Owner |
|---|---|---|---|
| FreeCAD user | Builds frames with the workbench commands. | Toolbars and the one **MaxProFrame** menu (`init_gui.py:MaxProFrame.Initialize`), task panels, the Python console. | — |
| FreeCAD host | Runs the add-on in-process; provides the document model, recompute, undo, preferences and Qt. | `Gui.addWorkbench(MaxProFrame())` in `init_gui.py`; `FreeCAD.ParamGet` in `ff_tools.py:get_param_group`. | FreeCAD project |
| Sketcher | Skeleton sketches; custom sections are sketches. | `package.xml` `<depend type="internal">Sketcher</depend>`; `Sketcher_NewSketch` on the Drawing Primitives toolbar. | FreeCAD project |
| Part, PartDesign | Solids and booleans of every profile and cut; borrowed commands `Part_Fuse`, `Part_Cut`, `PartDesign_Body`. | `package.xml` internal dependencies; `init_gui.py:MaxProFrame.Initialize` imports `PartGui`, `SketcherGui`, `PartDesignGui` so the borrowed commands exist. | FreeCAD project |
| TechDraw | Drawings, balloons, PDF export of every page. | `package.xml` internal dependency; `utilities.py:ExportTechDrawCommand` calls `TechDrawGui.exportPageAsPdf`. | FreeCAD project |
| Spreadsheet | BOM, Cut List and Piece Table output. | `doc.addObject("Spreadsheet::Sheet", …)` in `create_bom.py` and `create_piece_table_tool.py`. Not declared in `package.xml`. | FreeCAD project |
| Draft, Import | Fillets of profile sections; native DXF reader for section import. | `extrusions.py` imports `DraftGeomUtils`; `dxf_section_import.py` imports `Import`. Not declared in `package.xml`. | FreeCAD project |
| Addon Manager | Installs and updates the add-on from the `release` branch. | `package.xml` `<url type="repository" branch="release">`; see [deployment](deployment.md). | FreeCAD project |
| GitHub `sclMAX/MaxProFrame` | Source (`main`), the installable `release` branch, issues, CI. | `package.xml` `<url>` entries; [deployment](deployment.md). | sclMAX |
| Folder libraries | User profile catalogs with their section assets, in folders the user chooses or under `<FreeCAD user data>/MaxProFrame/profiles`. | `library_manager.py:get_default_user_profiles_dir`, `LibraryManager.registry_path`; see [libraries](../features/libraries/README.md). | The user |
| Library ZIP and DXF files | Untrusted input files the user imports. | `library_archive.py`, `dxf_section_import.py`; see the [threat model](../security/threat-model.md). | The user / third parties |

> Inferred: Draft, Import and Spreadsheet ship with every FreeCAD build, which would explain why `package.xml` does
> not declare them; see Open questions.

## Containers (C4 level 2)

MaxProFrame is a single deployable: the Python package `freecad.maxproframe`, shipped as the `freecad/` folder of the
`release` branch (`pyproject.toml` `[tool.setuptools.packages.find] include = ["freecad.maxproframe"]`). FreeCAD loads
it as that package (CHANGELOG v1.16.1), through two entry points: `init.py` (console and GUI, imports the package and
its `__version__`) and `init_gui.py` (GUI only, registers the workbench and its translations). Everything below runs
inside that one package; the boxes are its main module groups.

```mermaid
flowchart TB
    fc(["FreeCAD host"])
    subgraph pkg["freecad.maxproframe (one Python package)"]
        entry["Entry points<br/>init.py, init_gui.py"]
        cmds["Commands<br/>create_*_tool.py, utilities.py,<br/>populate_ids_tool.py, create_link.py"]
        panels["Task panels<br/>*_tool.py, parametric_line_panel.py,<br/>task_panel_widgets.py, recompute_gate.py"]
        objs["FeaturePython objects<br/>profile, trimmed_profile, extruded_cutout,<br/>drill_hole, interlock, folded_bar,<br/>folded_corner, profile_pattern, parametric_line"]
        geom["Geometry<br/>miter_geometry, interlock_geometry,<br/>folded_chain, unfolded_geometry, extrusions"]
        obs["Observers<br/>observers.py, interlock_highlight.py"]
        lib["Library manager<br/>library_manager, library_manager_dialog,<br/>section_library, library_archive,<br/>dxf_section_import, section_capture"]
        out["Output<br/>create_bom, piece_table, populate_ids,<br/>create_edit_balloons_tool"]
        prefs["Preferences<br/>ff_tools.get_param_group"]
        res[("resources/<br/>icons, ui, profiles, translations, help")]
    end
    fc -->|"imports"| entry
    entry -->|"Initialize imports"| cmds
    cmds --> panels
    panels --> objs
    objs --> geom
    objs --> obs
    cmds --> lib
    cmds --> out
    panels --> prefs
    lib --> res
    entry --> res
```

| Container part | Technology | Responsibility | Code | Deployed as |
|---|---|---|---|---|
| Entry points | Python, FreeCAD Gui API | Add the translation path, register the `MaxProFrame` workbench, its toolbars and menus; import every command module on first activation. | `init_gui.py:MaxProFrame.Initialize`, `init.py` | `freecad/maxproframe/` on the `release` branch |
| Commands | FreeCAD commands | One command per toolbar entry, registered by `ff_tools.py:add_command`; the full list is in [commands](../commands.md). | `create_*_tool.py`, `utilities.py`, `populate_ids_tool.py`, `create_link.py`, `edit_profile_tool.py` | same |
| Task panels | PySide/Qt, `.ui` forms | Collect parameters, preview, and commit one undo transaction. | `*_tool.py`, `ui_forms.py`, `resources/ui/*.ui`, `recompute_gate.py` | same |
| FeaturePython objects | FreeCAD `Part::FeaturePython` proxies | Parametric objects saved in `.FCStd` and rebuilt on recompute. | `profile.py:Profile`, `trimmed_profile.py:TrimmedProfile`, `extruded_cutout.py:ExtrudedCutout`, `drill_hole.py:DrillHole`, `interlock.py:Interlock`, `folded_bar.py:FoldedBar`, `folded_corner.py:FoldedCorner`, `profile_pattern.py:ProfilePattern`, `parametric_line.py:ParametricLine` | same |
| Geometry | OCC through `Part` | Pure shape computations behind the objects. | `miter_geometry.py`, `interlock_geometry.py`, `folded_chain.py`, `unfolded_geometry.py`, `extrusions.py` | same |
| Observers | FreeCAD document and selection observers | Keep folded bars and patterns following their pieces; highlight interlocks. | `observers.py`, `interlock_highlight.py` | same |
| Library manager | Python, JSON, ZIP, Qt dialog | System, user and folder libraries; section capture; DXF import; ZIP exchange. | `library_manager.py`, `library_manager_dialog.py`, `section_library.py`, `library_archive.py`, `dxf_section_import.py`, `section_capture.py`, `safe_xml.py` | same |
| Output | Spreadsheet, TechDraw | IDs, BOM, Cut List, Piece Table, balloons, PDF export. | `populate_ids.py`, `create_bom.py`, `piece_table.py`, `create_edit_balloons_tool.py`, `utilities.py` | same |
| Preferences | FreeCAD user parameters | Remembered panel values; one-time legacy migration. See [config](../operations/config.md). | `ff_tools.py:get_param_group` | same |
| Resources | SVG, PNG, `.ui`, JSON, `.qm` | Icons, forms, the three system libraries (`metal.json`, `wood.json`, `aluminium_extrusion.json`), translations (es, ru), library-manager help. | `resources/` | packaged by `[tool.setuptools.package-data]` |

Each capability has its own document: [profiles](../features/profiles/README.md), [cuts](../features/cuts/README.md),
[cutouts and holes](../features/cutouts-and-holes/README.md), [joints](../features/joints/README.md),
[folded bars](../features/folded-bars/README.md), [profile pattern](../features/profile-pattern/README.md),
[parametric line](../features/parametric-line/README.md), [libraries](../features/libraries/README.md),
[output](../features/output/README.md), [recompute and observers](../features/recompute-and-observers/README.md).

## Open questions

- `package.xml` declares Sketcher, Part, PartDesign and TechDraw only; the code also uses Spreadsheet
  (`create_bom.py`), Draft (`extrusions.py`: `DraftGeomUtils`) and Import (`dxf_section_import.py`). Should they be
  declared? (owner: sclMAX)
- macOS: the README says it is "expected to work but is not tested automatically"; is it a supported platform?
  (owner: sclMAX)
