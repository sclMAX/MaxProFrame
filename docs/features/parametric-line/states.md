---
title: Parametric line — states
owner: sclMAX
sources:
  - freecad/maxproframe/parametric_line.py
  - freecad/maxproframe/parametric_line_panel.py
  - freecad/maxproframe/parametric_line_drag.py
verified: 0e7f30c
status: current
---

# Parametric line — states

No status field is stored. The states below come from the `Direction` enumeration, from the outcome of `ParametricLine.execute`, and from the in-memory fields of the panel (`edited`, `lines`, `_closed`, `drag_plane`) and of `ViewDrag` (`click_taken`).

## Direction mode

```mermaid
stateDiagram-v2
    [*] --> Vertex2: command with two vertices
    [*] --> FromVertex: panel line, make_line_from_vertex
    state FromVertex {
        [*] --> Axis
        Axis --> Custom
        Custom --> Angle
        Angle --> Axis
        Custom --> Axis
        Axis --> Angle
        Angle --> Custom
    }
    Vertex2 --> FromVertex: property editor
    FromVertex --> Vertex2: property editor only
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | Vertex2 | `Activated` with exactly two selected vertices | not both of one sketch; no other task dialog | `CreateParametricLineCommand.Activated`, `_same_sketch`, `make_parametric_line` |
| — | Vertex2 | Document restore of a line saved without `Direction` | — | `_add_direction_properties` |
| — | Axis / Custom / Angle | Panel creates a line per vertex | value from `remembered_values` (default `-Z`) | `ParametricLineTaskPanel.__init__`, `_add`, `make_line_from_vertex` |
| Axis / Custom / Angle | any of them | Direction combo, or a drag: an axis of the plane when the snapped angle is 0, 90, 180 or −90, else `Angle` | panel open on the line | `_update`, `_set_fields`, `snapped_direction`, `AXIS_AT` |
| any | any | Property editor | none in code | FreeCAD property editor |

## Shape outcome of execute

```mermaid
stateDiagram-v2
    [*] --> Drawn: recompute, ends resolve
    Drawn --> Empty: zero custom vector or Length not above 0
    Empty --> Drawn: valid values, recompute
    Drawn --> Kept: a vertex does not resolve
    Kept --> Drawn: vertex resolves again
    Empty --> Kept: vertex breaks, then values become valid
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| any | Drawn | recompute | both ends resolve; for a direction mode also a non-zero direction and `Length > 0` | `ParametricLine.execute` (`Part.LineSegment(...).toShape()`) |
| any | Empty | recompute | direction mode and (`_direction` is `None` or `Length.Value <= 0`); checked before the vertices | `execute`: `PrintError(...)`, `obj.Shape = Part.Shape()` |
| any | Kept | recompute | an end is `None` (`_global_vertex` fails) and the direction checks pass | `execute`: `PrintError("<label> broken !")`, shape not assigned |

"Kept" means the line keeps whatever shape it had before. The code comment says "An invalid line draws nothing rather than the line it was before" for the direction checks only.

## Task panel session

```mermaid
stateDiagram-v2
    [*] --> Creating: command, not two vertices
    [*] --> Editing: double-click, Direction not Vertex2
    Creating --> Creating: pick adds or removes a line
    Creating --> Creating: Apply and continue
    Creating --> Closed: OK or Cancel
    Editing --> Closed: OK or Cancel
    Creating --> Closed: form destroyed
    Editing --> Closed: form destroyed
    Closed --> [*]
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | Creating | `show_panel(ParametricLineTaskPanel(verts))`; opens transaction "Create Parametric Line"; registers selection observer and `ViewDrag` | no other task dialog | `Activated`, `__init__`, `show_panel`, `_listen_to_the_view` |
| — | Editing | `setEdit(vobj, 0)`; opens transaction "Edit Parametric Line"; saves `EDITED_PROPERTIES` and expressions | `Direction != "Vertex2"`; no other task dialog | `ParametricLineViewProvider.setEdit`, `__init__` |
| Creating | Creating | vertex click: add, or remove if the vertex (or a panel line's start) already has a line | click not taken by the drag; same document | `addSelection`, `_pick`, `_line_of`, `_add`, `_remove` |
| Creating | Creating | Apply and continue: commit, empty `lines`, open a new "Create Parametric Line" | at least one line | `apply_and_continue`, `_enable_apply` |
| Creating | Closed | OK: `_remember`, then commit, or abort when there is no line | — | `accept` |
| Editing | Closed | OK: commit | — | `accept` |
| any | Closed | Cancel: abort transaction, then remove preview lines (create) or restore saved values and expressions (edit) | object still alive | `reject`, `_alive` |
| any | Closed | Qt `destroyed` on the form | — | `_stop_picking` (sets `_closed`, stops `ViewDrag`, removes observer) |

## Drag interaction (create panel only)

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Dragging: square click, P, or plane button
    Dragging --> Dragging: mouse move updates fields
    Dragging --> Dragging: P or plane button changes plane
    Dragging --> Idle: left click fixes values
    Dragging --> Idle: Esc or right click restores values
    Dragging --> Idle: last line removed or Apply and continue
    Idle --> [*]: panel closed
    Dragging --> [*]: panel closed
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| Idle | Dragging | left press on a square, `P`, or a plane button. Saves direction, plane, angle, length and first-line expressions in `_drag_saved` | `_can_drag()`: create mode, not closed, at least one line. A square must be on a plane not seen edge-on (< 10°, `EDGE_ON_ANGLE`) | `ViewDrag._on_button`, `plane_at`, `_on_key`, `cycle_plane`, `start_drag` |
| Dragging | Dragging | mouse move: `drag_to` snaps and writes the fields; first-line expressions on Length and Angle are cleared | ray meets the plane | `_on_move`, `_drag`, `drag_to`, `snapped_direction` |
| Dragging | Dragging | `P` or another plane button | keeps the original `_drag_saved` | `cycle_plane`, `start_drag` |
| Dragging | Idle | left press | — | `_on_button` → `_drag`, `finish_drag` |
| Dragging | Idle | `Esc` or right press | restores fields and expressions from `_drag_saved` | `_on_key`, `_on_button` → `cancel_drag` |
| Dragging | Idle | `lines` becomes empty; Apply and continue | — | `_update` (clears `drag_plane`), `apply_and_continue` → `finish_drag` |

A press taken by the drag sets `ViewDrag.click_taken`, so `addSelection` ignores the selection FreeCAD makes for that click. The flag is cleared on the next event loop after the release (`_release_click` via `QTimer.singleShot(0, …)`), on the next press, or by `stop`.

## Findings

1. **Broken vertices keep the old shape.** `execute` empties the shape for a zero vector or a non-positive length. When a vertex does not resolve it only prints `<label> broken !` and leaves `Shape` as it was. [errors.md](../../operations/errors.md) lists all three messages in one row with "the line's shape is emptied", which is true only for the first two.
2. **The property editor can set `Vertex2` on a line from a vertex.** The panel offers no `Vertex2` (`_build_form`), but the enumeration allows it. Such a line has an empty `Vertex2`, so `execute` reports "broken" and keeps its old shape. From then on `setEdit` returns `None`, so the line no longer opens its panel.
3. **The fast path opens no transaction of its own.** `make_parametric_line` calls `addObject` and `recompute` without `openTransaction`. The panel paths always open one.
   > Inferred: FreeCAD's command framework may wrap `AlterDoc` commands in an Undo step; this repository does not show it.
4. **A dialog closed without OK or Cancel leaves its transaction open.** `_stop_picking` (on `destroyed`) neither commits nor aborts. A comment in `__init__` names this case ("FreeCAD may close the dialog without OK or Cancel: clicks then stop adding lines") and handles only the picking.
5. **Plane buttons ignore the edge-on rule.** The squares and `P` use `usable_planes()`, but a plane button calls `start_drag(plane)` for any plane, including one seen edge-on.

## Open questions

- Finding 1: should a broken line empty its shape like the other invalid cases, or should errors.md be corrected? TBD (owner: sclMAX)
- Finding 2: should `Vertex2` be refused for a line without a `Vertex2` link? TBD (owner: sclMAX)
- Finding 3: is joining two vertices one Undo step? TBD (owner: sclMAX)
- Finding 4: is the open transaction after an external close intended? TBD (owner: sclMAX)
- Finding 5: should the plane buttons be disabled for edge-on planes? TBD (owner: sclMAX)
