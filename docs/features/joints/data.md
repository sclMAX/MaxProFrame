---
title: Joints — data model
owner: sclMAX
sources:
  - freecad/maxproframe/interlock.py
  - freecad/maxproframe/interlock_geometry.py
  - freecad/maxproframe/tab_interlock.py
  - freecad/maxproframe/tab_geometry.py
  - freecad/maxproframe/miter_finger_interlock.py
  - freecad/maxproframe/miter_finger_geometry.py
  - freecad/maxproframe/create_interlock_tool.py
  - freecad/maxproframe/interlock_highlight.py
  - freecad/maxproframe/unfolded_geometry.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/extruded_cutout.py
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/_utils.py
verified: 5027b899
status: current
---

# Joints — data model

An Interlock is an `App::FeaturePython` with an `Interlock` proxy and no shape (`interlock.py:Interlock`), saved in
the `.FCStd` like any FreeCAD object. Every Interlock has the same property set. `Interlock.add_properties` adds all
of it, and `show_kind_properties` hides what the other kind uses. The miter marker and its two faces are added only
by `add_miter_properties`. Three variants exist:

| Variant | Kind | Marker | Where it lives | Pieces |
|---|---|---|---|---|
| Fingers at a folded corner | `Fingers` | none | listed in the bar's `Interlocks` | none: the bar cuts them in its unfold |
| Fingers at an End Miter corner | `Fingers` | `AtEndMiter` True | no bar lists it (`on_folded_corner` is False) | two `FingerPiece` (`_Fg`), roles `FingersA`, `FingersB` |
| Tabs at a T joint | `Tabs` | none | no bar lists it | `TabPiece` (`_Tb`) and `SlotPiece` (`_Sl`), roles `Tabs`, `Slots` |

```mermaid
erDiagram
    CONTAINER ||--o{ INTERLOCK : "holds (place_in_container_of)"
    CONTAINER ||--o{ INTERLOCK_PIECE : "holds"
    FOLDED_BAR |o--o{ INTERLOCK : "Interlocks (folded-corner Fingers)"
    INTERLOCK }o--|| PROFILE : "PieceA"
    INTERLOCK }o--|| PROFILE : "PieceB"
    INTERLOCK |o--o| PIECE_UNDER : "CrossbarFace, RailFace or FaceA, FaceB"
    INTERLOCK_PIECE }o--|| INTERLOCK : "Interlock"
    INTERLOCK_PIECE }o--|| PIECE_UNDER : "baseObject (piece, face)"
    PIECE_UNDER }o--|| PROFILE : "stack ends on (base_profile)"
    PIECE_UNDER ||--o{ TRIM : "stack may hold End Miter, Extend Cut"
    INTERLOCK {
        string Kind "Fingers or Tabs"
        bool AtEndMiter "miter corner only"
        int Count
        length FingerWidth
        enum Tip
        length TipSize
        length Depth "Fingers"
        length Clearance
        bool Flip "Fingers"
        length Length "Tabs"
    }
    INTERLOCK_PIECE {
        string Name "base Name plus _Tb, _Sl or _Fg"
        string InterlockRole "Tabs, Slots, FingersA, FingersB"
        length Length "to the tab or finger tips"
    }
    PIECE_UNDER {
        string kind "Profile, trim, cutout, drill hole or piece"
    }
```

- **CONTAINER** is the folder, `App::Part` or Body that holds the bar, the crossbar piece or the first piece. The
  factories call `ff_tools.place_in_container_of` before linking anything (`make_interlock`, `make_tab_interlock`,
  `make_miter_fingers`, `tab_interlock._make_piece`). The comment there says why: "a Part receiving it would pull in
  what it links".
- **PROFILE**: `PieceA` and `PieceB` always link the tube profiles at the bottom of each stack
  (`folded_chain.base_profile`). The `interlock.py` docstring says that keeps the link when a trim, cutout or drill hole
  is later made on one of the tubes. Both must be straight, but for fingers at a folded corner: a
  [bent piece](../profiles/README.md#bent-pieces) is refused (`tab_interlock.refuse_bent_tubes`).
- **PIECE_UNDER** is the newest piece of the tube when the Interlock was made (`profile_pattern.newest_piece` in
  `tab_interlock._located` and `miter_finger_interlock._located`). Its face is remembered as a plane local to the
  profile (see [Face snapshots](#face-snapshots)).
- **TRIM**: the miter-finger pieces read the End Miter of each tube against the other
  (`miter_finger_interlock._end_miter`). Tabs read the Extend Cut against the rail, if any
  (`tab_interlock._end_plane`). See [cuts](../cuts/data.md).
- **FOLDED_BAR** and its `Interlocks` property are documented in [folded bars](../folded-bars/README.md). The bar folds a
  new `_Tb`, `_Sl` or `_Fg` piece as the newest piece of its tube (`folded_bar.follow_new_pieces`).

## Data dictionary

### Interlock, group "Base" and "Interlock"

| Property | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| `MaxProFrameVersion` | `App::PropertyString` | Version that created the object | read-only (editor mode 1) | — | `Interlock.add_properties` |
| `PieceA` | `App::PropertyLink` | Folded corner: the tube before the corner in chain order. Miter corner: the tube of the first face given, which owns the first finger. Tabs: the crossbar. | a profile (`base_profile`) | — | `make_interlock`, `make_miter_fingers`, `make_tab_interlock` |
| `PieceB` | `App::PropertyLink` | The other tube (Tabs: the rail) | a profile | — | same |
| `Kind` | `App::PropertyEnumeration` | Shape of the interlock | `Fingers`, `Tabs` (`interlock_geometry.KINDS`); set to `Fingers` when first added. Read-only only on a miter-corner Interlock. | — | `Interlock.add_properties`, `make_interlock` (from its `values`), `make_tab_interlock`, `make_miter_fingers`; the enumeration list is reset in `onDocumentRestored` |
| `AtEndMiter` | `App::PropertyBool` | Marks Fingers at an End Miter corner | `True`; read-only and hidden; present only on such Interlocks | — | `add_miter_properties` |
| `FaceA`, `FaceB` | `App::PropertyLinkSubGlobal` | Piece under each tube's fingers and its inner wall face | read-only; miter corner only | — | `make_miter_fingers`; renamed by `tab_interlock._name_faces` |
| `PointA`, `NormalA`, `AnchorA`, `PointB`, `NormalB`, `AnchorB` | `App::PropertyVector` | Face plane and section anchor shift when picked, local to the profile | read-only and hidden; miter corner only | mm | `make_miter_fingers` (`face_snapshot`) |

### Interlock, group "Fingers" (shared with Tabs)

The panel fields bound these values: Count 1 to `MAX_COUNT` (99), lengths 0 to `MAX_SIZE` (1000 mm)
(`create_interlock_tool.py:_build_form`). The property editor has no such limits. The geometry checks below apply on
both paths.

| Property | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| `Count` | `App::PropertyInteger` | Number of fingers (Fingers) or tabs (Tabs) | Fingers ≥ 2 (`FingerSettings.check`), Tabs ≥ 1 (`TabSettings.check`). Defaults: 3 on the object, 2 set by `make_tab_interlock`, 3 by `make_miter_fingers`. | count | panel (`_make`, `_apply`), property editor |
| `FingerWidth` | `App::PropertyLength` | Fingers: width of every finger but the two outermost, centered. Tabs: the tab width. | 0 = Even (`FingerSettings.widths`, `TabSettings.bounds`); the narrowest finger must be wider than `Clearance`; tabs must leave a gap (`tabs_misfit`) | mm | same |
| `Tip` | `App::PropertyEnumeration` | Corners of each tip | `Square`, `Chamfer`, `Round` (`TIPS`); default `Square` | — | same |
| `TipSize` | `App::PropertyLength` | Chamfer leg or radius of the tip corners, in the wall plane | 0 up to a maximum rounded down to 0.1 mm (`TIP_STEP`). Fingers: (narrowest − clearance) / 2 (`FingerSettings.check`). Tabs: `tab_geometry._Layout._check_tips`. Used only for Chamfer or Round; the panel disables it for Square (`_enable_tip_size`). | mm | same |
| `Depth` | `App::PropertyLength` | Depth of the finger band | 0 = Automatic: `unfolded_geometry.automatic_step_depth`, the larger of wall thickness and outer corner radius. Folded corner: the step-depth checks of the unfold (`unfolded_geometry._bends`: `check_step`, `check_step_fit`). Miter corner: from the thicker wall to half the shallower tube, rounded down to 0.1 mm (`miter_finger_geometry._Layout._check_depth`). Hidden on Tabs. | mm | same |
| `Clearance` | `App::PropertyLength` | Fingers: gap between every pair of mating faces, half on each side. Tabs: growth of each slot, half on each side of the tab. | ≥ 0 | mm | same |
| `Flip` | `App::PropertyBool` | The second tube owns the first finger | default False; hidden on Tabs | — | same |

### Interlock, group "Tabs"

| Property | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| `Length` | `App::PropertyLength` | How far the tabs go across the rail wall, along the rail-face normal from its outer face | 0 = Automatic, the rail wall thickness (`TabSettings.tab_length`); a negative value is refused; hidden on Fingers | mm | panel, property editor |
| `CrossbarFace`, `RailFace` | `App::PropertyLinkSubGlobal` | Crossbar piece and the wall that carries the tabs; rail piece and the face the slots go through | read-only (`show_kind_properties`); hidden on Fingers | — | `make_tab_interlock`; renamed by `_name_faces` |
| `CrossbarPoint`, `CrossbarNormal`, `CrossbarAnchor`, `RailPoint`, `RailNormal`, `RailAnchor` | `App::PropertyVector` | Face plane and section anchor shift when picked, local to the profile | read-only and hidden | mm | `make_tab_interlock` (`face_snapshot`) |

`interlock_settings` reads these properties into a `FingerSettings` or `TabSettings` (`interlock_geometry.py`). An
unknown `Kind` raises `ValueError`. A Tabs Interlock saved before `Length` existed reads it as 0.

### Interlock pieces (`TabPiece`, `SlotPiece`, `FingerPiece`)

These are `Part::FeaturePython` objects whose proxy subclasses `extruded_cutout.ExtrudedCutout`, so they carry every
cutout property (`ExtrudedCutout.__init__`: `PID`, profile data, `Width`, `Height`, `Length`, `Cutout`,
`CuttingAngleA`, `CuttingAngleB`, …). `Sketch`, `ExtrusionLength` and `CutType` are hidden, and neither the pattern
properties nor `CutoutWarning` are added (`tab_interlock._InterlockPiece.__init__`, `add_pattern_properties`). The common properties are documented in
[cutouts and holes](../cutouts-and-holes/README.md). This feature adds or overrides:

| Property | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| `Interlock` | `App::PropertyLinkGlobal` | The Interlock this piece shapes | read-only | — | `_InterlockPiece.__init__` |
| `InterlockRole` | `App::PropertyString` | Role of the piece | `Tabs`, `Slots`, `FingersA`, `FingersB` (`interlock.py` constants); read-only and hidden | — | `_InterlockPiece.__init__` from the class `role` |
| `baseObject` | `App::PropertyLinkSub` | Piece under it and the face picked on it | renamed as its shape changes | — | `_make_piece`, `_name_faces`, `give_back` |
| `Length` | `App::PropertyLength` | Length to the tab or finger tips | the piece under it plus the reach of the tips past its end, never shorter | mm | `TabPiece._update_structure_data`, `FingerPiece._update_structure_data` |
| `CuttingAngleA`, `CuttingAngleB` | `App::PropertyString` | Copied from the piece under it | — | — | `_InterlockPiece._update_structure_data` |
| `Cutout` | `App::PropertyBool` | Has a cutout | `_Sl`: True. `_Tb` and `_Fg`: the value of the piece under it. | — | `_update_structure_data` |

Names: `<base.Name><suffix>`, labels `<base.Label><suffix>`, suffix `_Tb`, `_Sl` or `_Fg`
(`tab_interlock._make_piece`). The Interlock label is `Interlock_<PieceA.Label>_<PieceB.Label>` (all three factories).

### Face snapshots

A Tabs or miter-corner Interlock keeps each of its two faces as a link and as a plane: `(point, normal, anchor)`
local to the profile placement (`tab_interlock.face_snapshot`). On every recompute, `found_face` first takes the
linked face if it still lies on that plane. Otherwise it takes the face on that plane nearest the remembered point,
and reads `?FaceN` as `FaceN`. The anchor term moves the plane with the section when the profile's anchor changes.
Before a piece reshapes, `_detach_faces` clears the face names linked on it, and `_name_faces` sets them again from
the new shape. The `_detach_faces` docstring says this avoids FreeCAD's "missing element reference" reports.

### Runtime only (not saved)

- `Interlock.dumps` and `loads` return None, so the proxy saves no state. `interlock.EDIT_PANEL` is a module global
  set when `create_interlock_tool` is imported.
- A document saved without the GUI holds no view providers. When it opens in the GUI, `Interlock.onDocumentRestored`
  gives the Interlock and its pieces theirs (`view_restore.py:restore_view`, `VIEW_PROVIDERS`).
- The highlight overlay is a Coin `SoAnnotation` in the scene graph. It is no document object and nothing is saved
  (`interlock_highlight.py` docstring, `InterlockOverlay.show`).
- The panel's remembered settings are user parameters (see [config](../../operations/config.md)).

## Money rules

None. Interlocks hold no prices. The piece's `Price` and `ApproxWeight` come from `ExtrudedCutout` and are covered in
[cutouts and holes](../cutouts-and-holes/README.md).

## Retention

An Interlock lives as long as the document, unless it is deleted. Deleting one also deletes its pieces
(`Interlock.unsetupObject`). Deleting a bar deletes the Interlocks that no other bar lists
(`folded_bar.remove_interlocks`).

## Findings

- The `InterlockRole` tooltip reads "Tabs or Slots" (`tab_interlock._InterlockPiece.__init__`), but `FingerPiece`
  sets `FingersA` or `FingersB`. The property is hidden, so users do not see the stale text.
- Every Interlock carries the Tabs properties (`Length`, `CrossbarFace`, …) and every Fingers one shows them hidden,
  including folded-corner Interlocks that never use them (`Interlock.add_properties`). This follows from "a later kind
  adds its group of properties" (`interlock.py` docstring); it is recorded here, not a defect.
