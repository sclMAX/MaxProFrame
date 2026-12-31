---
title: Cutouts and holes — flows
owner: sclMAX
sources:
  - freecad/maxproframe/extruded_cutout.py
  - freecad/maxproframe/drill_hole.py
  - freecad/maxproframe/create_extruded_cutout_tool.py
  - freecad/maxproframe/create_drill_hole_tool.py
  - freecad/maxproframe/bent_axis.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/_utils.py
verified: 5027b899
status: current
---

# Cutouts and holes — flows

All flows run in the FreeCAD GUI thread. A failed recompute shows up as an invalid object: `obj.isValid()` is false,
and `error_messages.py:failures` turns that into one line per object with `getStatusString()`. The face panel and the
Drill Hole panel show that line and stay open. The depth panel shows the status only on a bent piece, and its OK does not
check it ([README findings](README.md#findings)). Nothing is retried automatically. The user changes a value or a pick and the panel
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
    alt not a profile, not a face, curved, end face, bend of a Folded Bar, bent piece in error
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
    opt bent piece: curved face, end, or piece in error
        C-->>U: _refuse_bend, FrameForgeException (not caught by the command)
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
- `face_problem` is not applied on this path. Only a bent piece has its face checked, by `_refuse_bend`, before the
  transaction opens. See [README findings](README.md#findings).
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
    opt cutout_moved: its bent piece changed under it
        P->>D: write_runs empty, recompute (shown where it is now)
    end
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

What the depth panel says, in its warning label (`CreateExtrudedCutoutTaskPanel._show_pattern`):

- On a bent piece, for a cutout in error: its status string, and nothing else.
- Otherwise the pattern warnings, then the `CutoutWarning` of the cutout.
- A new text scrolls the panel to the label. The number field being typed in stays in sight first
  (`DrillHoleTaskPanel._tell`, `error_messages.py:bring_into_sight`).

## Cutout recompute

```mermaid
sequenceDiagram
    autonumber
    participant D as Document
    participant E as ExtrudedCutout.execute
    participant B as bent_axis
    participant T as cut_tools
    participant K as OCC
    D->>E: recompute (_cut)
    E->>E: pattern_offsets (more than 1000 raises)
    E->>B: bent_path (bent piece in error raises)
    E->>E: runs_changed, section_moved (raise)
    E->>E: cut_face (missing face raises), side_changed (raises)
    alt bent piece
        E->>E: _bent_cut: regions, copies along the run, depth (raises)
    else straight, more than one offset
        E->>E: profile_path_direction (end face raises)
    end
    E->>E: keep_runs (bent piece)
    alt Sketch or baseObject missing
        E-->>D: Error printed, Shape unchanged
    else no closed wire
        E->>E: Shape = uncut copy of the base
    else closed wires
        E->>E: straight: translate faces by each offset
        E->>T: faces, -normal, CutType, ExtrusionLength
        T->>K: extrude (One wall: common with sample lines)
        alt straight, no wall under any region
            T-->>E: None, Shape = uncut copy, warning
        else tools
            E->>K: base.Shape.cut(tools)
            Note over E,K: straight, a pattern or nothing cut: idle_tools tells the copies that cut nothing
        else bent, nothing cut
            E-->>D: raise, Shape unchanged
        end
    end
    E->>E: _update_structure_data (PID, size, Length, angles), unless it failed
    E->>E: _warn: CutoutWarning, empty after an error
```

- Raised before the `try` (the object is in error): `Cutout / Hole: the pattern makes <n> cutouts, at most 1000.`,
  `Cutout / Hole: no face to cut.`, `Cutout / Hole: <body> no longer has the face <face>.`, and `Cutout / Hole: the
  face is square to the profile axis, the pattern has no direction.`. The comments in `execute` say this is on
  purpose: "too many cutouts fail the recompute, as a drill hole does". All that a bent piece refuses is raised there too:
  the messages are in [errors](../../operations/errors.md).
- Also raised there, on a straight piece with an Extend / Cut and no End Miter: `Cutout / Hole: a dimension of <sketch> is
  taken from an edge of the piece that moved without it. …`, when FreeCAD lost that edge (`measured_from_moved_edge`). FreeCAD leaves the sketch at the old distance.
- After the `try`, a cutout that takes nothing off a bent piece raises `Cutout / Hole: the sketch cuts nothing of …`:
  "never an uncut piece that looks right" (`ExtrudedCutout._cut`). On a straight piece it is a warning.
- A `Part.OCCError` while looking for the copies that cut nothing is ignored: the cut is made, without a warning.
- Only `FrameForgeException` inside the `try` is caught and printed as `Error: …`. An OCC error or any other exception
  in the boolean escapes, and the object is in error.
- `_uncut_shape` copies the base shape with its placement moved into the geometry, because FreeCAD replaces the
  placement of an assigned shape during a recompute.
- The panel warning "A cutout reaches past the end of the face." comes from `CreateExtrudedCutoutTaskPanel._pattern_warnings`.
  It does not stop OK. On a bent piece the end is that of the straight or bend the sketch is in (`pattern_extents`).
  Overlapping copies get no warning. The panel shows the `CutoutWarning` of the cutout after it.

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
    P->>P: _pick: _piece_problem, face_problem, nearest marker, _set_depth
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
- The warning label shows the `ReferenceWarning` of the hole, then the lines on overlapping holes (`_show_warning`). The
  message label below it shows what the last pick explained, then the error of the preview (`_show_messages`). A new text
  scrolls the panel to its label, with the number field being typed in kept in sight first (`_tell`). So does a text the
  panel opens with (`create_extend_cut_tool.py:show_panel`).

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
    P->>P: _follow_names (names the reference has now)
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
    H->>H: bent_path (bent piece in error raises)
    H->>H: hide the pieces underneath
    H->>R: reference(fp), or _bent_reference on a bent piece
    alt ReferenceName differs from face/vertex
        R->>R: new snapshot (face not planar raises)
    else same reference
        R->>R: runs_changed (raises), resolve vertex, follow along, or warn
        R->>R: _keep_names (names of now)
    end
    R-->>H: vertex, normal, face center, face
    H->>H: _plane_axes (face square to axis raises)
    H->>H: pattern_positions (none or more than 1000 raises)
    opt bent piece
        H->>H: bent_centers: carry the centers back (past the end of the run raises)
    end
    H->>K: disks, cut_tools, base.Shape.cut
    alt no hole cuts
        H-->>D: raise _drills_nothing, Shape unchanged
    else some holes cut nothing
        H->>H: _idle_warning added to ReferenceWarning
    end
    H->>H: _update_structure_data
```

`DrillHole.execute` catches nothing, so every error above puts the object in error. The panel shows it through
`_failures` or the caught exception (`DrillHoleTaskPanel._preview`). Reference states are in
[states](states.md#drill-hole-reference).

## Checks of the make_ functions

The factories check their arguments before they make anything, and raise `ValueError` with the reason. They open no
transaction and recompute nothing, so other problems show only at the recompute. Their use from scripts is in
[scripting](../../scripting.md#holes-and-cutouts).

| Check | `drill_hole.py:make_drill_hole` | `create_extruded_cutout_tool.py:make_cutout_sketch`, `make_extruded_cutout` |
|---|---|---|
| The object exists | a Name or Label not found, or shared by several objects (`_utils.py:resolve_object`) | not checked: they take the object itself |
| The object is a profile, trim, cutout or drill hole | `<label> is not a profile` (`_checked_face`) | not checked |
| One face name | more or fewer than one | not checked: the first one is checked and cut |
| The face and vertex exist | the message gives the valid range (`_utils.py:check_subelement`) | the face, on a bent piece only (`_refuse_bend`) |
| The vertex is on the plane of the face | the message names the valid ones, or the closest (`_utils.py:check_choice`). On a bent piece it must also be in a run of the face (`bent_face_vertices`) | no vertex |
| Bent piece: flat side, piece not in error, no Link | `bent_axis.py:bent_path`, `bent_face_problem` | the same, by `_refuse_bend` |
| Point on a bend of a Folded Bar | a bar is not a profile: refused | `tube_face`, with the reason |

`make_drill_hole` lets two cases through on a straight piece, and their recompute fails: a face that is not planar, and an
end face. On a straight piece `make_extruded_cutout` takes any face name: a wrong one shows at the recompute as
`Cutout / Hole: <body> no longer has the face <face>.` `make_cutout_sketch` adds the sketch first and reads the outline of
the face after, so a wrong face name on a straight piece raises with the sketch already in the document.
