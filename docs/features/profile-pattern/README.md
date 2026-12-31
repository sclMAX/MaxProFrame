---
title: Profile Pattern — overview
owner: sclMAX
sources:
  - freecad/maxproframe/profile_pattern.py
  - freecad/maxproframe/create_profile_pattern_tool.py
  - freecad/maxproframe/observers.py
  - freecad/maxproframe/create_link.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/ff_tools.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/error_messages.py
verified: a65d5221
status: current
---

# Profile Pattern

Profile Pattern repeats one piece as `App::Link` copies along a straight edge. The piece can be a profile, a trimmed
profile, a cutout, a drill hole or a whole Folded Bar (`create_profile_pattern_tool.py:is_piece`). Each copy links
the piece, so a change to the piece shows on every copy. The BOM, the Cut List and the Piece Table count every copy as
one more piece with the piece's ID (`profile_pattern.py` module docstring, `create_bom.py:traverse_assembly`
branch `is_pattern_link`). The object is an `App::FeaturePython` with the `ProfilePattern` proxy
(`profile_pattern.py:make_profile_pattern`).

Main use cases:

- **Count and pitch.** `Count` copies, `Pitch` apart center to center, in the sense of the edge, against it
  (`Inverted`), or `Count` on each side (`Symmetric`). The piece does not move
  (`profile_pattern.py:count_and_pitch_steps`).
- **Between faces.** `Count` pieces, the original included, between two planar faces with equal free gaps. The piece
  itself is moved to the slot next to the first face through the `OffsetX` / `OffsetY` of its profile
  (`profile_pattern.py:between_faces_moves`, `move_piece`).
- **Follow the newest piece.** A trim, cutout or drill hole made from the piece after the pattern shows on every copy:
  at the next recompute, also without the GUI, the copies are relinked to the end of the piece's chain
  (`profile_pattern.py:newest_piece`, `follow_newest_pieces`, `NewestPieceObserver`).
- **Follow a resized frame.** When a new size makes FreeCAD lose or reassign the names of the direction edge or the
  faces (`?Edge1`), the pattern finds the element again at the place it remembered and relinks it
  (`profile_pattern.py:find_element`, `_KEPT_ELEMENTS`).
- **Edit.** Double-click the pattern to reopen the panel on it (`ViewProviderProfilePattern.doubleClicked`,
  `setEdit`). Deleting the pattern deletes its copies and keeps the piece (`ProfilePattern.unsetupObject`).
- **Create from a script.** `make_profile_pattern` works without the GUI and checks its references before it makes
  anything (see [flows](flows.md#create-a-pattern-from-a-script)). The API is in
  [scripting](../../scripting.md#patterns-links-and-lines).

## Patterns of bent pieces

A [bent piece](../profiles/README.md#bent-pieces) can be repeated as any other piece.

| Piece | Count and pitch | Between faces |
|---|---|---|
| Straight | yes | yes, along an edge across the piece |
| Over one arc | yes, along any straight edge | only along the axis of the arc: in the plane of the bend the offsets would change its radius |
| Over several edges | yes, along any straight edge | no: "… is a bent piece: this tool does not follow its bends yet." |

The direction is always a straight edge: a pattern does not follow a bent path. Code:
`profile_pattern.py:between_faces_problem`, `offset_axes`, `profile_chain.py:chain_problem`.

The user guide is [docs/tutorial.md, section "Profile Pattern"](../../tutorial.md#profile-pattern). Terms such as
*piece*, *trim* and *profile* are in the [glossary](../../glossary.md); profiles are described in
[profiles](../profiles/README.md) and trims in [cuts](../cuts/README.md).

## Components (C4 level 3)

The whole workbench runs inside the FreeCAD process: see [C4 context](../../architecture/c4-context.md).

```mermaid
flowchart TB
    subgraph gui["FreeCAD GUI (workbench code)"]
        cmd["ProfilePatternCommand"]
        panel["ProfilePatternTaskPanel"]
        ref["ReferenceLabel"]
        vp["ViewProviderProfilePattern"]
        fields["expression_fields"]
    end
    subgraph app["FreeCAD App (document objects)"]
        proxy["ProfilePattern proxy"]
        geo["element tracking: find_element, _KEPT_ELEMENTS"]
        obs["NewestPieceObserver (PieceFollower)"]
        links["Copies: App::Link via add_link"]
    end
    piece["Piece: profile, trim, cutout, drill hole, Folded Bar"]
    prefs["FreeCAD parameters Mod/MaxProFrame"]
    cmd --> panel
    vp -->|"setEdit"| panel
    panel --> ref
    panel --> fields
    panel -->|"make_profile_pattern, set properties, recompute"| proxy
    panel -->|"Profile Pattern Auto Preview"| prefs
    proxy --> geo
    proxy -->|"create, place, PID"| links
    links -->|"LinkedObject"| piece
    proxy -->|"Between faces: OffsetX / OffsetY"| piece
    obs -->|"relink before recompute"| links
```

| Component | Responsibility | Code |
|---|---|---|
| ProfilePatternCommand | Registers `MaxProFrame_ProfilePattern` (toolbar after Drill Hole, `init_gui.py`); active when a document is open; opens the panel with the current selection | `create_profile_pattern_tool.py:ProfilePatternCommand` |
| ProfilePatternTaskPanel | Picks (piece, direction edge, two faces) with Change buttons, mode fields, live preview inside one transaction, OK / Cancel | `create_profile_pattern_tool.py:ProfilePatternTaskPanel` |
| ReferenceLabel | One reference row: object label elided in the middle, sub-element kept whole, full name as tooltip | `create_profile_pattern_tool.py:ReferenceLabel` |
| picked / element_kind | Resolve a click through Parts and folders to the first real object; classify a straight edge or a planar face | `create_profile_pattern_tool.py:picked`, `element_kind` |
| make_profile_pattern | Checks the references, the mode and the sense, creates the object in the document of the piece, places it in the piece's container before linking, sets the values | `profile_pattern.py:make_profile_pattern` |
| ProfilePattern | Properties (see [data](data.md)), `execute` places the copies, drops extra copies, keeps copies' visibility, exposes copies as sub-objects | `profile_pattern.py:ProfilePattern` |
| Element tracking | Remembers the edge and faces in the frame of their profile's path; finds them again after a resize | `profile_pattern.py:remember_elements`, `element_snapshot`, `find_element` |
| NewestPieceObserver | `PieceFollower` subclass: relinks copies to the newest piece at the next recompute; after Undo / Redo re-remembers elements and shows the newest piece | `profile_pattern.py:NewestPieceObserver`, `ensure_observer` |
| ViewProviderProfilePattern | Empty display mode, icon, claims the copies as tree children, double-click edit | `profile_pattern.py:ViewProviderProfilePattern` |
| add_link | Creates each copy: `App::Link` with `Part::AttachExtensionPython`, `MapMode` `Deactivated`, `MaxProFrameVersion`, `PID` | `create_link.py:add_link` |
| place_in_container_of | Puts the pattern and each copy in the nearest folder, else Part/Body, of the piece | `ff_tools.py:place_in_container_of`, `nearest_group` |

## Depends on / used by

- **Uses**
  - [Profiles](../profiles/README.md): Between faces reads and writes the profile's `OffsetX` / `OffsetY` and needs
    an attached profile (`MapMode` not `Deactivated`); `offset_axes` reads its `AttachmentOffset`
    (`profile_pattern.py:between_faces_problem`, `offset_axes`, `move_piece`). The piece's profile gives the copies'
    `PID` (`ProfilePattern._place_copies`). `profile_chain.py:chain_problem` and `refuse_chain` refuse Between faces
    for a piece over several edges.
  - [Cuts](../cuts/README.md): `trimmed_profile.py:_target_frame`, `_on_plane`, `face_normal`,
    `MISSING_ELEMENT_PREFIX` (the same element re-finding as Extend / Cut). `create_extend_cut_tool.py:_trim_chain`,
    `_in_document`, `_selected_items` and `create_end_miter_tool.py:GAP_DELAY_MS`, `_alive_document`
    are reused by the panel.
  - [Cutouts and holes](../cutouts-and-holes/README.md): `drill_hole.py:_builds_on` decides which trim or cutout
    builds on a piece (`newest_piece`).
  - [Recompute and observers](../recompute-and-observers/README.md): `observers.py:PieceFollower`, `ensure`. The
    panel does **not** use `recompute_gate.py`; it guards its own recompute with `_recomputing`, `_pending` and
    `_deferred` (`ProfilePatternTaskPanel._update_preview`, `_defer`). `error_messages.py:failures` and `color_errors`
    give the panel its error text and color, and `view_restore.py:restore_view` gives a pattern saved without the GUI
    its view provider.
  - `expression_fields.py`: `bind`, `count_field`, `length_field`, `expression_of`, `expressions_of`,
    `restore_expressions`, `length_text` (Fx on `Count` and `Pitch`).
  - FreeCAD preference `Profile Pattern Auto Preview`, listed in [config](../../operations/config.md).
- **Used by**
  - [Output](../output/README.md): `create_bom.py` counts each copy as its piece under the copy's label;
    `populate_ids.py` (`profile_source`, `pattern_copies`, `sync_copies`, `originals`) and `populate_ids_tool.py`
    give copies the piece's ID. Copies are detected by `_utils.py:is_pattern_link`.
  - [Folded bars](../folded-bars/README.md) and [Joints](../joints/README.md) reuse helpers of this module:
    `newest_piece`, `container_placement`, `placed`, `global_shape`, `global_element`, `is_planar_face`
    (`folded_bar.py`, `create_folded_bar_tool.py`, `folded_chain.py`, `folded_bar_ends.py`, `folded_bent.py`,
    `unfolded_bent.py`, `miter_finger_interlock.py`, `tab_interlock.py`,
    `create_interlock_tool.py`, `interlock_highlight.py`, `unfolded_geometry.py`, `folded_geometry.py`), as do
    [Cuts](../cuts/README.md) (`create_extend_cut_tool.py`) and
    [Output](../output/README.md) (`populate_ids.py`).

> Inferred: those geometry helpers (`placed`, `container_placement`, `global_shape`) are general utilities that
> live in `profile_pattern.py` for historical reasons; other features import them from here.

Error texts are listed in [flows](flows.md#error-messages); the [error catalog](../../operations/errors.md) links there.

## Open questions

- Should `Pitch` 0 be refused? The panel allows 0 (`length_field(0.0, MAX_PITCH, …)`) and `execute` places every copy
  on the piece. TBD (owner: sclMAX)
- `Count` is capped at `MAX_COUNT` (10000) but `Symmetric` doubles it to 20000 Links. Is that the intended limit?
  TBD (owner: sclMAX)
- When the mode goes from Between faces back to Count and pitch, the piece keeps the offsets Between faces gave it
  (see [states, findings](states.md#findings)). Intended? TBD (owner: sclMAX)
- Should `make_profile_pattern` refuse what the panel refuses: an object that is no piece, a curved edge, faces that
  are not two planar ones? Today the recompute refuses some of it and nothing refuses the rest (see
  [states, findings](states.md#findings)). TBD (owner: sclMAX)

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Glossary](../../glossary.md) · [Docs map](../../README.md)
