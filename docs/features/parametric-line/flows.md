---
title: Parametric line — flows
owner: sclMAX
sources:
  - freecad/maxproframe/parametric_line.py
  - freecad/maxproframe/parametric_line_panel.py
  - freecad/maxproframe/parametric_line_drag.py
  - freecad/maxproframe/expression_fields.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/view_restore.py
verified: 5027b899
status: current
---

# Parametric line — flows

Rules shared by every flow:

- **Previews are the real objects.** Panel lines are document objects created inside an open transaction and recomputed on every field change. OK commits them, and Cancel aborts the transaction and removes them (`ParametricLineTaskPanel._update`, `accept`, `reject`).
- **Cancel does not rely on Undo.** "With Undo off the transaction keeps nothing", so `reject` also deletes the preview lines or writes the saved values back by hand.
- **Picks are deferred.** `addSelection` never changes the document during FreeCAD's selection dispatch. It schedules `_pick` with `QTimer.singleShot(0, …)`.
- **No retries or timeouts.** Each failure is reported once, to the Report view or the panel status label. The catalog is in [errors](../../operations/errors.md#parametric-line-parametric-line).

## Create: two vertices joined at once

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as CreateParametricLineCommand
    participant M as make_line_between_vertices
    participant Doc as Document
    participant L as ParametricLine
    U->>C: M, L with a selection
    alt another task dialog open
        C-->>U: Report view warning, nothing made
    else two vertices, not both of one sketch
        C->>M: the two vertices, active document
        M->>M: _vertex checks both
        M->>Doc: addObject Part::FeaturePython "ParametricLine"
        M->>L: Vertex1, Vertex2 (Direction stays Vertex2)
        M->>Doc: recompute
        Doc->>L: execute, segment between global points
    else any other selection
        C->>C: open the panel (next flow)
    end
```

## Create: lines from vertices in the panel

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant P as ParametricLineTaskPanel
    participant Prefs as Preferences
    participant Doc as Document
    participant Sel as Gui.Selection
    P->>Prefs: remembered_values
    P->>Doc: openTransaction "Create Parametric Line"
    P->>Doc: make_line_from_vertex per preselected vertex
    P->>Sel: clearSelection, addObserver
    loop each click
        U->>Sel: click
        Sel->>P: addSelection, deferred _pick
        alt vertex with a panel line
            P->>Doc: removeObject line
        else new vertex
            P->>Doc: make_line_from_vertex
        else not a vertex
            P-->>U: status "Click a vertex: only a vertex starts a line."
        end
        P->>Doc: write fields to every line, recompute
    end
    alt OK
        P->>Prefs: _remember
        P->>Doc: commitTransaction, or abort when no line
    else Cancel
        P->>Doc: abortTransaction, remove lines, recompute
    end
```

- A zero custom vector shows "The custom vector is zero: give X, Y or Z." in the panel, and `execute` empties those lines (`_update`, [states](states.md#shape-outcome-of-execute)).
- When the only line is removed, its Length and Angle expressions are kept in `_expressions` and given to the next line added (`_remove`, `_add`).
- **Apply and continue** does what OK does (`_update`, `_remember`, `commitTransaction`) and then copies the first line's expressions forward. It unbinds the Fx fields, empties `lines` and opens a new "Create Parametric Line" transaction (`apply_and_continue`). It is enabled only while `_can_drag()` holds (`_enable_apply`).

## Create from a script

`parametric_line.py:make_line_from_vertex` and `make_line_between_vertices` work with or without the GUI, in `doc` or, by default, in the active document. They open no transaction. Each argument is checked before anything is made; a wrong one raises `ValueError`, not translated.

| Argument | Accepted | Refused | Code |
|---|---|---|---|
| vertex | (object, or its Name or Label in `doc`; `"VertexN"`, or a list or tuple of that one name, the form `Vertex1` reads back) | an object that is not found, a list of no name or of several, a vertex the shape does not have. An object with no shape yet is accepted without a check | `_vertex`, `_utils.py:resolve_object`, `check_subelement` |
| `direction` | an axis of `AXES`, `"Custom"`, `"Angle"` | any other, `"Vertex2"` too | `_utils.py:check_choice` |
| `plane` | one of `PLANES`, or `None` (`XY` is kept) | any other | `check_choice` |

`make_line_between_vertices` always recomputes the document. `make_line_from_vertex` does unless `recompute=False`, which is what the panel passes. `length`, `custom` and `angle` are not checked ([states, finding 6](states.md#findings)).

## Drag to set direction and length

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant V as ViewDrag
    participant P as ParametricLineTaskPanel
    participant Doc as Document
    U->>V: left press on a square (or P)
    V->>V: redraw, plane_at over usable_planes
    V->>P: start_drag(plane), save start values
    loop mouse move
        U->>V: move
        V->>V: _ray, plane_point
        V->>P: drag_to(point, fine = Shift)
        P->>P: snapped_direction, clear first-line expressions
        P->>Doc: _set_fields, _update, recompute
    end
    alt left press
        V->>P: _drag, finish_drag
    else right press or Esc
        V->>P: cancel_drag
        P->>Doc: restore expressions and fields, recompute
    end
    V->>V: click_taken until release is processed
```

Failure paths: no ray from the view (`_ray` returns `None`), a ray parallel to the plane (`plane_point` returns `None`), or no newest line whose vertex resolves (`drag_anchor` returns `None`). In each case the event is ignored. Without a 3D view that supports `addEventCallbackPivy` (offscreen), no `ViewDrag` is created and only the plane buttons remain (`_listen_to_the_view`).

## Edit a line from the panel

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant VP as ParametricLineViewProvider
    participant P as ParametricLineTaskPanel
    participant L as ParametricLine
    participant Doc as Document
    U->>VP: double-click line
    alt Direction is Vertex2 or mode not 0
        VP-->>U: setEdit returns None, no panel
    else another task dialog open
        VP-->>U: warning, setEdit returns False
    else
        VP->>P: ParametricLineTaskPanel(edited)
        P->>L: _add_direction_properties
        P->>P: save EDITED_PROPERTIES and expressions
        P->>Doc: openTransaction "Edit Parametric Line"
        U->>P: change fields
        P->>L: write values, recompute
        alt OK
            P->>Doc: commitTransaction
        else Cancel
            P->>Doc: abortTransaction
            P->>L: restore saved values and expressions
            P->>Doc: recompute
        end
        P->>Doc: closeDialog, resetEdit
    end
```

The edit panel has no selection observer, no drag and no Apply button (`show_panel`, `getStandardButtons`, `_can_drag`).

## Recompute and document restore

```mermaid
sequenceDiagram
    autonumber
    participant Doc as Document
    participant L as ParametricLine
    participant Src as Vertex source
    Doc->>L: onDocumentRestored
    L->>L: _migrate_local_links, _add_direction_properties, restore_view
    Doc->>L: execute
    L->>Src: _global_vertex(Vertex1)
    alt direction mode with zero vector or Length not above 0
        L-->>Doc: PrintError, empty Shape, return
    else both ends resolve
        L->>L: to_local = group placement inverse
        L-->>Doc: Shape = LineSegment
    else an end missing
        L-->>Doc: PrintError "label broken !", Shape unchanged
    end
```

The line is then recomputed through FreeCAD's normal dependency graph whenever a linked vertex or an expression input changes. Profiles that use the line as a path follow it (see [Profiles flows](../profiles/flows.md) and [Recompute and observers](../recompute-and-observers/README.md)).

> Inferred: the recompute order (vertex source, then line, then profiles) follows from the `Vertex1`/`Vertex2` links and the profile's `Target` link; no workbench code orders it explicitly.
