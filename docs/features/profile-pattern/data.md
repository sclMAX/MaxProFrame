---
title: Profile Pattern — data model
owner: sclMAX
sources:
  - freecad/maxproframe/profile_pattern.py
  - freecad/maxproframe/create_profile_pattern_tool.py
  - freecad/maxproframe/create_link.py
  - freecad/maxproframe/_utils.py
verified: 8c47f7fd
status: current
---

# Profile Pattern — data model

All entities are FreeCAD document objects saved in the `.FCStd`, except `KEPT_ELEMENTS`, which lives only in memory
(`profile_pattern.py:_KEPT_ELEMENTS`, "Kept out of the proxy, which is saved with the document";
`ProfilePattern.dumps` returns `None`).

```mermaid
erDiagram
    CONTAINER ||--o{ PROFILE_PATTERN : "holds (nearest folder, else Part/Body)"
    CONTAINER ||--o{ COPY_LINK : holds
    CONTAINER ||--o{ PIECE : holds
    PROFILE_PATTERN }o--|| PIECE : "Piece"
    PROFILE_PATTERN ||--o{ COPY_LINK : "Copies"
    COPY_LINK }o--|| NEWEST_PIECE : "LinkedObject"
    PIECE ||--o| NEWEST_PIECE : "end of trim / cutout chain"
    PIECE }o--o| PROFILE : "built on (offsets, PID)"
    PROFILE_PATTERN }o--|| EDGE_HOLDER : "Edge (one straight edge)"
    PROFILE_PATTERN }o--o{ FACE_HOLDER : "Faces (two planar faces)"
    PROFILE_PATTERN ||--o| KEPT_ELEMENTS : "in memory"
    PROFILE_PATTERN {
        link Piece
        linksubglobal Edge
        enum Mode
        int Count
        length Pitch
        enum Sense
        linksublistglobal Faces
        length Gap
        length Spacing
        linklist Copies
        string MaxProFrameVersion
    }
    COPY_LINK {
        link LinkedObject
        placement Placement
        string PID
        string MaxProFrameVersion
        enum MapMode
    }
    KEPT_ELEMENTS {
        tuple Edge
        list Faces
    }
```

- **PIECE** is what `Piece` names: a profile, trimmed profile, cutout, drill hole or Folded Bar
  (`create_profile_pattern_tool.py:is_piece`). The copies link the **NEWEST_PIECE**, which is the piece itself when
  nothing is built on it (`profile_pattern.py:newest_piece`).
- **PROFILE** is `_utils.py:get_profile_from_trimmedbody(piece)`: the profile under the trims and cutouts. For a
  Folded Bar or a free object it is the piece itself.
- **EDGE_HOLDER** / **FACE_HOLDER** are any objects whose shapes hold the picked elements, usually the frame. A click
  is resolved through Parts and folders to the first object that is not one (`create_profile_pattern_tool.py:picked`).
  The face holders cannot be the piece or any object in its trim chain (`_pick`, `_faces_on`).
- **CONTAINER**: `make_profile_pattern` and `ProfilePattern._new_copy` call `ff_tools.py:place_in_container_of(…,
  piece)` before anything is linked. The copies are claimed as tree children of the pattern
  (`ViewProviderProfilePattern.claimChildren`) but stay in the piece's container.

## Data dictionary

Pattern properties are added in `profile_pattern.py:ProfilePattern.__init__`. Lengths are FreeCAD `PropertyLength`
values; the code reads them in mm (`Pitch.Value`). "Panel" means
`create_profile_pattern_tool.py:ProfilePatternTaskPanel._apply_to`, which writes properties in the order of `VALUES`
and skips `Count` / `Pitch` when an expression drives them.

| Entity.field | Type | Meaning | Valid values | Units | Written by |
|---|---|---|---|---|---|
| ProfilePattern.Piece | `App::PropertyLink` (group Pattern) | The piece the copies repeat | panel: an `is_piece` object, not a pattern copy (`_pick_piece`); `make_profile_pattern` takes any object | — | `make_profile_pattern`, panel, property editor |
| ProfilePattern.Edge | `App::PropertyLinkSubGlobal` | Straight edge the copies follow; its sense is first vertex to last (`edge_direction`) | a straight edge (`_utils.py:is_straight_edge`), checked at recompute; panel: not on a pattern copy (`_pick`). `make_profile_pattern` checks only that the edge exists | — | `make_profile_pattern`, panel, `ProfilePattern._direction` (relink after resize) |
| ProfilePattern.Mode | `App::PropertyEnumeration` | Placement mode, see [states](states.md#mode-and-sense) | `Count and pitch`, `Between faces` (`MODES`) | — | `make_profile_pattern` (default `Count and pitch`), panel, property editor |
| ProfilePattern.Count | `App::PropertyIntegerConstraint` | Count and pitch: copies (on each side when Symmetric). Between faces: pieces, the original included | 1 to `MAX_COUNT` = 10000, step 1 | count | `make_profile_pattern` (default 1), panel, expression (Fx) |
| ProfilePattern.Pitch | `App::PropertyLength` | Count and pitch: center to center | ≥ 0; panel field 0 to `MAX_PITCH` = 1e6 | mm | `make_profile_pattern` (default `DEFAULT_PITCH` = 100.0), panel, expression (Fx) |
| ProfilePattern.Sense | `App::PropertyEnumeration` | Count and pitch: along the edge, against it, or both | `Edge sense`, `Inverted`, `Symmetric` (`SENSES`) | — | `make_profile_pattern` (default `Edge sense`), panel, property editor |
| ProfilePattern.Faces | `App::PropertyLinkSubListGlobal` | Between faces: the two planar faces, first first | two planar faces (`is_planar_face`), checked at recompute; kept but unused in Count and pitch. `make_profile_pattern` checks only that each face exists | — | `make_profile_pattern`, panel, `ProfilePattern._faces` (relink after resize) |
| ProfilePattern.Gap | `App::PropertyLength`, read-only | Between faces: free room between the pieces and to each face | ≥ 0 (`max(gap, 0.0)`) | mm | `ProfilePattern._between_faces` only |
| ProfilePattern.Spacing | `App::PropertyLength`, read-only | Between faces: center to center (`Gap` + piece width along the edge) | ≥ 0 | mm | `ProfilePattern._between_faces` only |
| ProfilePattern.Copies | `App::PropertyLinkList`, read-only | The Links the pattern keeps, in placement order | copies alive in the document (`alive_copies`) | — | `ProfilePattern._place_copies`, `_drop_extra_copies` |
| ProfilePattern.MaxProFrameVersion | `App::PropertyString` (group MaxProFrame), read-only | Workbench version that created the object | `version.py:__version__` | — | `ProfilePattern.__init__` |
| Copy.LinkedObject | `App::Link` property | The newest piece of the pattern's piece | `newest_piece(Piece)` | — | `_new_copy`, `_place_copies`, `follow_newest_pieces` |
| Copy.Placement | `App::Link` property | Piece placement moved by the copy's step, in the container's coordinates | — | mm | `_place_copies` (changed only beyond `MOVE_TOLERANCE` = 1e-7) |
| Copy.PID | `App::PropertyString` (group MaxProFrame) | Piece ID, the same as the piece's profile (or the piece) | see [output](../output/README.md) | — | `create_link.py:add_link` (""), `_place_copies`, `populate_ids.py:sync_copies` |
| Copy.MaxProFrameVersion | `App::PropertyString` | Workbench version | — | — | `create_link.py:add_link` |
| Copy.MapMode | attachment (`Part::AttachExtensionPython`) | Copies are not attached | `Deactivated` | — | `create_link.py:add_link` |
| Copy.Visibility | FreeCAD | Follows the pattern's visibility | — | — | `_new_copy`, `ProfilePattern._show_copies_as` |
| KEPT_ELEMENTS[(doc, pattern)].Edge | `(object name, point, vector)` or `None` | Where the edge is: a point of its line and its direction, in the frame of the path of the profile it is built on. On an object built on no profile, or on a bent piece over several edges, the frame is the object's own placement (`_holder_frame`) | — | mm | `remember_elements`, `ProfilePattern._direction` |
| KEPT_ELEMENTS[(doc, pattern)].Faces | list of `(object name, point, vector)` | Face center and normal, same frame | — | mm | `remember_elements`, `ProfilePattern._faces` |

The copy's name is `<piece Label>_Link`, the pattern's `<piece Name>_Pattern` with label `<piece Label>_Pattern`
(`_new_copy`, `make_profile_pattern`).

## Derived values

| Value | Rule | Code |
|---|---|---|
| Copies needed | Count and pitch: `Count` (Edge sense, Inverted) or `2 × Count` (Symmetric). Between faces: `Count − 1` | `copies_needed`, `count_and_pitch_steps` |
| Count and pitch move | `direction × step × Pitch`, steps `1..Count`, negated for Inverted, both signs for Symmetric | `ProfilePattern.execute` |
| Between faces gap | `(abs(second − first) − Count × width) / (Count + 1)`, width = extent of the newest piece along the edge; fails below `−MOVE_TOLERANCE` | `between_faces_moves`, `extent_along` |
| Offset directions | what `OffsetX` and `OffsetY` of the piece's profile move it along: the axes of its path frame, turned by its `BendRoll` when it has one ([profiles data](../profiles/data.md#group-bend)) | `offset_axes` |
| Face position | projection of the face's center of mass on the direction | `face_position` |

Constants and tolerances: `ACROSS_TOLERANCE` 1e-6 (cosine; the edge must be across the profile),
`MOVE_TOLERANCE` 1e-7 mm, `ELEMENT_TOLERANCE` 1e-3 mm, `ELEMENT_ANGLE_TOLERANCE` 1e-5, `SHOW_RETRY_MS` 50,
`SHOW_TRIES` 60 (`profile_pattern.py`). System-wide limits are in [nfr](../../architecture/nfr.md).

## Retention

The pattern and its copies live in the document until deleted; deleting the pattern deletes its copies
(`ProfilePattern.unsetupObject`). `_KEPT_ELEMENTS` entries are dropped when the pattern or its document is deleted
(`NewestPieceObserver.slotDeletedObject`, `slotDeletedDocument`) and rebuilt on opening (`onDocumentRestored`).
