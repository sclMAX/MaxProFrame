---
title: Cutouts and holes — flows
owner: sclMAX
sources:
  - freecad/maxproframe/extruded_cutout.py
  - freecad/maxproframe/drill_hole.py
  - freecad/maxproframe/create_extruded_cutout_tool.py
  - freecad/maxproframe/create_drill_hole_tool.py
verified: 0e7f30c
status: current
---

# Cutouts and holes — flows

All flows run in the FreeCAD GUI thread. A failed recompute shows up as an invalid object: `obj.isValid()` is false,
and `create_end_miter_tool.py:_failures` turns that into one line per object with `getStatusString()`. The panels
show that line and stay open. Nothing is retried automatically. The user changes a value or a pick and the panel
recomputes again.

## Guided cutout

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as AddExtrudedCutoutCommandClass
    participant F as CutoutTaskPanel
    participant D as Document
    participant S as Sketcher
    participant O as _DepthAfterSketch
    participant P as CreateExtrudedCutoutTaskPanel
    U->>C: Cutout / Hole (M, H)
    C->>F: show_panel(CutoutTaskPanel(selection))
    U->>F: click a face
    F->>F: face_at, face_problem
    alt not a profile, not a face, curved, end face, bend of a Folded Bar
        F-->>U: reason in the message label, no face taken
    end
    U->>F: OK
    alt no face picked
        F-->>U: Select a planar face ..., stays open
    else face picked
        F->>D: openTransaction Create Cutout
        F->>D: make_cutout_sketch, make_extruded_cutout, CutType One wall
        F->>D: recompute
        alt _failures or exception
            F->>D: abortTransaction, recompute
            F-->>U: error shown, stays open
        else valid
            F->>D: commitTransaction
            F->>O: register for slotResetEdit
            F->>S: setEdit(sketch) on next event
            U->>S: draw closed shapes, close sketch
            S->>O: slotResetEdit
            O->>P: show depth panel (created)
            U->>P: cut type, depth, pattern (preview on each change)
            alt OK
                P->>D: write, recompute, commitTransaction, hide sketch
            else Cancel and Yes
                P->>D: abortTransaction, Delete Cutout (cutout and sketch)
            end
        end
    end
```

- Cancel in the face panel creates nothing: "Nothing was created before OK" (`CutoutTaskPanel.reject`).
- `_edit_sketch` opens the sketch only when no task dialog is active. When another dialog is open, the cutout stays
  committed with `One wall` and the depth panel does not open (`_edit_sketch`: "another one open leaves the sketch
  closed").
- An empty sketch, or one with no closed wire, leaves the piece uncut and shows no error
  (`ExtrudedCutout.execute`).
- The depth panel previews in a loop: `_write` + `recompute`, repeated while a change arrived during the recompute.
  OK or Cancel pressed during a recompute is deferred until it ends (`_apply`, `_defer`).

## Cutout from a preselected face and sketch

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as AddExtrudedCutoutCommandClass
    participant B as folded_bar
    participant D as Document
    participant P as CreateExtrudedCutoutTaskPanel
    U->>C: select one face and one sketch, Cutout / Hole
    C->>C: _is_face_and_sketch
    opt face of a Folded Bar
        C->>B: segment_at(bar, face, picked point)
        alt bend or no single tube
            B-->>C: reason
            C-->>U: FrameForgeException (not caught by the command)
        end
    end
    C->>D: openTransaction Create Cutout
    C->>D: place_in_container_of(sketch), make_extruded_cutout (Through All)
    opt the piece is folded by a bar
        C->>D: recompute (the bar folds the cutout in this Undo step)
    end
    C->>D: commitTransaction, then obj.recompute when not folded
    C->>P: showDialog(depth panel, created False)
```

- `_create_from_selection` raises `FrameForgeException` for "No face selected. Please select a face." and "Both a
  valid sketch and an object with a shape must be selected.". `Activated` does not catch them.
  > Inferred: `_is_face_and_sketch` has already checked exactly one face and one sketch, so the "No face selected"
  > branches cannot be reached from `Activated`.
- `face_problem` is not applied on this path. See [README findings](README.md#findings).
- Cancel in that depth panel (`created=False`) keeps the cutout and restores the values it opened with.

## Edit a cutout

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant V as ViewProviderExtrudedCutout
    participant P as CreateExtrudedCutoutTaskPanel
    participant D as Document
    participant S as Sketcher
    U->>V: double-click cutout
    V->>P: showDialog(panel on the cutout)
    P->>D: openTransaction Edit Cutout
    alt change cut type, depth or pattern
        P->>D: _write, recompute (preview)
    else Edit sketch
        P->>D: commitTransaction
        P->>S: close panel, setEdit(sketch)
        S-->>P: sketch closed, the panel opens again
    end
    alt OK
        P->>D: _write, recompute, commitTransaction
    else Cancel
        P->>D: abortTransaction, restore values and expressions, recompute
    end
```

The context menu entry **Edit sketch** opens the sketch alone, without the depth panel
(`ViewProviderExtrudedCutout.setupContextMenu` → `_edit_sketch(doc, name)`). After **Edit sketch** in the panel,
Cancel restores only the cut type, depth and pattern. The sketch edit was committed in its own step.

## Cutout recompute

```mermaid
sequenceDiagram
    autonumber
    participant D as Document
    participant E as ExtrudedCutout.execute
    participant T as cut_tools
    participant K as OCC
    D->>E: recompute
    E->>E: pattern_offsets (more than 1000 raises)
    E->>E: cut_face (missing face raises)
    opt more than one offset
        E->>E: profile_path_direction (end face raises)
    end
    alt Sketch or baseObject missing
        E-->>D: Error printed, Shape unchanged
    else no closed wire
        E->>E: Shape = uncut copy of the base
    else closed wires
        E->>E: translate faces by each offset
        E->>T: faces, -normal, CutType, ExtrusionLength
        T->>K: extrude (One wall: common with sample lines)
        alt no wall under any region
            T-->>E: None, Shape = uncut copy, warning
        else tools
            E->>K: base.Shape.cut(tools)
            Note over E,K: a pattern, or nothing cut: idle_tools tells the copies that cut nothing
        end
    end
    E->>E: _update_structure_data (PID, size, Length, angles)
```

- Raised before the `try` (the object is in error): `Cutout / Hole: the pattern makes <n> cutouts, at most 1000.`,
  `Cutout / Hole: no face to cut.`, `Cutout / Hole: <body> no longer has the face <face>.`, and `Cutout / Hole: the
  face is square to the profile axis, the pattern has no direction.`. The comments in `execute` say this is on
  purpose: "too many cutouts fail the recompute, as a drill hole does".
- Only `FrameForgeException` inside the `try` is caught and printed as `Error: …`. An OCC error or any other exception
  in the boolean escapes, and the object is in error.
- `_uncut_shape` copies the base shape with its placement moved into the geometry, because FreeCAD replaces the
  placement of an assigned shape during a recompute.
- The panel warning "A cutout reaches past the end of the face." comes from `CreateExtrudedCutoutTaskPanel._pattern_warnings`.
  It does not stop OK. Overlapping copies get no warning. The panel shows the `CutoutWarning` of the cutout after it.

## Drill holes with a pattern

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant P as DrillHoleTaskPanel
    participant G as RecomputeGate
    participant D as Document
    participant H as DrillHole
    U->>P: Drill Hole (M, D)
    U->>P: click a face
    P->>P: _pick: face_problem, nearest marker, _set_depth
    alt refused
        P-->>U: reason, nothing changes
    end
    U->>P: click a marker, set offsets, diameter, pattern
    P->>P: overlap warnings, Pattern N holes, Pending changes
    P->>G: _update_preview after GAP_DELAY_MS, held during a recompute
    P->>D: openTransaction Create Drill Hole
    P->>D: make_drill_hole (first time or new base), _apply_to
    D->>H: recompute
    alt failure
        H-->>P: _failures or exception, shown as error
    else valid
        H-->>P: Preview updated
    end
    alt Apply and continue
        P->>D: force preview, commitTransaction
        P->>P: forget preview, face and point, keep values
        U->>P: click the next face (on this hole or another piece)
    else OK
        P->>D: force preview, commitTransaction, remember diameter
    else Cancel
        P->>D: abortTransaction, drop leftover preview
    end
```

- OK and **Apply and continue** recompute with the panel values first and refuse while `_error` is set
  (`accept`, `apply_and_continue`). The panel stays open with the error.
- Clicks, previews and buttons that arrive during a recompute wait for it to end (`RecomputeGate.wait` / `defer`).
  The reason is in [recompute and observers](../recompute-and-observers/README.md).
- A click on the preview itself stands for the face or vertex of its base (`_on_base`, `_base_element`). A click on a
  Folded Bar stands for the tube under it (`_from_bar`). On a bend it is refused with "Click a straight part of the
  folded bar.".
- A click on a marker is handled in the Coin mouse callback. The selection FreeCAD makes under it is cleared and
  ignored (`_on_mouse_button`, `_marker_click`).
- A new base drops the preview and makes another one, because a drill hole is named after its base
  (`_preview`). Its expressions carry over (`_forget_preview`, `restore_expressions`).

## Edit a drill hole

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant V as ViewProviderDrillHole
    participant P as DrillHoleTaskPanel
    participant D as Document
    participant H as DrillHole
    U->>V: double-click hole
    V->>P: show_panel(edited hole)
    P->>D: openTransaction Edit Drill Hole
    U->>P: change values, or pick another face or piece
    P->>D: _apply_to, recompute
    opt baseObject moved to another piece
        H->>H: onChanged: show the old base unless built on, _relabel
    end
    alt OK and nothing changed
        P->>D: abortTransaction (no Undo step)
    else OK with changes
        P->>D: commitTransaction
    else Cancel
        P->>D: abortTransaction, _restore stored values, recompute
    end
```

## Drill hole recompute

```mermaid
sequenceDiagram
    autonumber
    participant D as Document
    participant H as DrillHole.execute
    participant R as DrillHole.reference
    participant K as OCC
    D->>H: recompute
    alt baseObject has no face
        H-->>D: raise Drill Hole: no face to drill.
    end
    H->>H: hide the pieces underneath
    H->>R: reference(fp)
    alt ReferenceName differs from face/vertex
        R->>R: new snapshot (face not planar raises)
    else same reference
        R->>R: resolve vertex, follow along, or warn
    end
    R-->>H: vertex, normal, face center, face
    H->>H: _plane_axes (face square to axis raises)
    H->>H: pattern_positions (none or more than 1000 raises)
    H->>K: disks, cut_tools, base.Shape.cut
    H->>H: _update_structure_data
```

`DrillHole.execute` catches nothing, so every error above puts the object in error. The panel shows it through
`_failures` or the caught exception (`DrillHoleTaskPanel._preview`). Reference states are in
[states](states.md#drill-hole-reference).
