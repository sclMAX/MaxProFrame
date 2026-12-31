---
title: Parametric line — overview
owner: sclMAX
sources:
  - freecad/maxproframe/parametric_line.py
  - freecad/maxproframe/parametric_line_panel.py
  - freecad/maxproframe/parametric_line_drag.py
  - freecad/maxproframe/expression_fields.py
  - freecad/maxproframe/qt_lifetime.py
  - freecad/maxproframe/init_gui.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/profile_factory.py
verified: a65d5221
status: current
---

# Parametric line

A parametric line is a skeleton segment that profiles can use as their path. It has two forms. It can join two vertices, or it can start at one vertex and run along a direction for a given length. Its ends follow the vertices it links when they move. The class is `freecad/maxproframe/parametric_line.py:ParametricLine`, a `Part::FeaturePython` proxy (`make_line_from_vertex`, `make_line_between_vertices`). The original author is Christophe Grellier (`parametric_line.py` header).

Main use cases:

- **Join two vertices at once.** Select two vertices, not both of the same sketch, then run `MaxProFrame_ParametricLine` ("Create a Parametric Line", shortcut `M, L`). One line is made with `Direction = "Vertex2"` (`CreateParametricLineCommand.Activated`, `_same_sketch`).
- **Lines from vertices along a direction.** With any other selection, including none, the command opens `ParametricLineTaskPanel`. It previews one line per selected vertex. A click on a vertex adds a line from it, and a second click removes that line. The direction is a global axis, an angle in a global plane or a custom vector, and the length can be an expression (`parametric_line_panel.py` module docstring, `_pick`).
- **Draw by dragging.** In the same panel, a click on the XY, XZ or YZ square at the start of the newest line (or `P`) starts a drag in that plane. The angle snaps every 15° and the length to 10 mm, or 1 mm with Shift (`parametric_line_drag.py` module docstring, `snapped_direction`).
- **Edit a line from a vertex.** A double-click opens the panel on that line with its own transaction. A line that joins two vertices has no panel (`ParametricLineViewProvider.setEdit`).
- **Create from a script.** `make_line_from_vertex` and `make_line_between_vertices` work without the GUI and check their arguments before they make anything (see [flows](flows.md#create-from-a-script)). The API is in [scripting](../../scripting.md#patterns-links-and-lines).
- **Apply and continue.** Commits the current lines as one Undo step and keeps the panel open, with the same values, for more lines (`ParametricLineTaskPanel.apply_and_continue`).

The user guide is the "Parametric Line" section of [docs/tutorial.md](../../tutorial.md). This folder describes how the feature is built. Terms such as *path* come from [Profiles](../profiles/README.md) and the [glossary](../../glossary.md).

## Components (C4 level 3)

The whole workbench runs inside the FreeCAD process: see [C4 context](../../architecture/c4-context.md).

```mermaid
flowchart TB
    subgraph gui["FreeCAD GUI (workbench code)"]
        cmd["CreateParametricLineCommand"]
        panel["ParametricLineTaskPanel"]
        drag["ViewDrag"]
        snap["snapped_direction, plane_at, plane_point"]
        vp["ParametricLineViewProvider"]
        expr["expression_fields"]
    end
    subgraph app["FreeCAD App (document objects)"]
        factory["make_line_from_vertex"]
        joinf["make_line_between_vertices"]
        line["ParametricLine proxy"]
        geom["_global_vertex, _direction, angle_direction"]
    end
    sel["Gui.Selection"]
    view["3D view (Coin scene, events)"]
    prefs["FreeCAD parameters Mod/MaxProFrame"]
    doc["FreeCAD document"]
    profiles["Profiles feature"]
    cmd -->|"two vertices"| joinf --> line
    cmd -->|"otherwise"| panel
    vp -->|"setEdit"| panel
    panel --> factory --> line
    panel -->|"observer"| sel
    panel --> drag --> view
    drag --> snap
    panel --> expr
    panel -->|"last OK values"| prefs
    panel -->|"transactions, recompute"| doc
    line --> geom
    profiles -->|"path source"| line
```

| Component | Responsibility | Code |
|---|---|---|
| CreateParametricLineCommand | Registers `MaxProFrame_ParametricLine` (`CmdType` `AlterDoc`, `Accel` `M, L`), active when a document is open. It refuses while another task dialog is open, joins two vertices directly, and otherwise shows the panel | `parametric_line.py:CreateParametricLineCommand`, `_task_dialog_open`, `_selected_vertices`, `_same_sketch` |
| ParametricLine | Adds the properties (see [data](data.md)), draws the segment in `execute`, migrates old documents in `onDocumentRestored`, where a line saved without the GUI also gets its view provider ([view restore](../recompute-and-observers/states.md#view-of-an-object-opened-in-the-gui)) | `parametric_line.py:ParametricLine` |
| make_line_from_vertex | Factory for a line from a vertex along a direction, with an optional recompute | `parametric_line.py:make_line_from_vertex` |
| make_line_between_vertices | Factory for a line that joins two vertices; always recomputes the document. The command uses it | `parametric_line.py:make_line_between_vertices` |
| Argument checks | Find the object of a vertex by object, Name or Label, and refuse a vertex, direction or plane that does not exist | `parametric_line.py:_vertex`, `_utils.py:resolve_object`, `check_subelement`, `check_choice` |
| Geometry helpers | Global point of a `(object, ["VertexN"])` link; global unit direction; the angle in a plane; placement of the parent group | `parametric_line.py:_global_vertex`, `_direction`, `angle_direction`, `_group_placement` |
| ParametricLineViewProvider | Tree icon `line.svg`; opens the edit panel for lines from a vertex; saves only the object name | `parametric_line.py:ParametricLineViewProvider` |
| ParametricLineTaskPanel | Form (direction, X/Y/Z, plane, angle, length, drag buttons), preview lines, vertex picks, transactions, OK / Cancel / Apply and continue, remembered values | `parametric_line_panel.py:ParametricLineTaskPanel`, `remembered_values`, `show_panel` |
| ViewDrag | Draws the plane squares in the scene graph, listens to mouse and keys of the 3D view, and forwards drag events to the panel | `parametric_line_drag.py:ViewDrag` |
| Drag math | Ray–plane hit, picking a square, edge-on test, snapping angle and length | `parametric_line_drag.py:plane_point`, `plane_at`, `edge_on`, `snapped_direction` |
| expression_fields | Length and Angle spin boxes (Length in the unit of the user), Fx binding to the first line, reading and restoring expressions | `expression_fields.py:length_field`, `angle_field`, `bind`, `unbind`, `expressions_of`, `restore_expressions` |
| qt_lifetime | Keeps the panel form and the dialog button row from being freed under live PySide wrappers | `qt_lifetime.py:keep_alive_until_destroyed`, `invalidate_wrapper_on_destroy` |

## Depends on / used by

- **Uses**
  - FreeCAD preferences `User parameter:BaseApp/Preferences/Mod/MaxProFrame` (`ff_tools.py:get_param_group`). The panel reads its starting values there and stores them on OK and on Apply and continue (`remembered_values`, `_remember`). The keys and defaults are listed in [config](../../operations/config.md#parametric-line-parametric_line_panelpy).
  - FreeCAD's selection observer API (`Gui.Selection.addObserver` in `show_panel`) and the Coin event callbacks of the active 3D view (`ViewDrag.listen`). Of the shared helpers of [Recompute and observers](../recompute-and-observers/README.md) the panel uses only the Qt lifetime guards (`qt_lifetime`), and the line itself `view_restore.py:restore_view`; the panel uses neither the recompute gate nor the shared observer registry. It recomputes the document itself on each field change (`ParametricLineTaskPanel._update`).
- **Used by**
  - [Profiles](../profiles/README.md): a `ParametricLine` object picked whole counts as a path source (`profile_factory.py:is_path_source`). A profile then links one of its edges through `Target` (see [profiles data](../profiles/data.md)).
  - The workbench toolbar "MaxProFrame Drawing Primitives" (`init_gui.py`, `toolbox_drawing`).

Report view errors and warnings are catalogued in [errors](../../operations/errors.md#parametric-line-parametric-line); a broken line keeps its old shape (see [states](states.md#findings)).

> Inferred: vertex links are global (`App::PropertyLinkSubGlobal`) so that a Part receiving a line does not pull in the profiles whose vertices it measures. The comment on `LINK_TYPE` says this, and CHANGELOG.md describes the same fix for **Create a Part**.

## Open questions

See [states](states.md#open-questions).

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Profiles](../profiles/README.md) · [Glossary](../../glossary.md) · [Docs map](../../README.md)
