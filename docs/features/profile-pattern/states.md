---
title: Profile Pattern — states
owner: sclMAX
sources:
  - freecad/maxproframe/profile_pattern.py
  - freecad/maxproframe/create_profile_pattern_tool.py
  - freecad/maxproframe/observers.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/view_restore.py
verified: a65d5221
status: current
---

# Profile Pattern — states

There is no status property. The states below come from the enumerations (`Mode`, `Sense`), from FreeCAD's valid or
invalid object status after `execute`, from the copies list, from the in-memory element tracking and from the panel's
fields. The follow mark of the observer is shared with Folded Bars and described in
[recompute and observers](../recompute-and-observers/README.md); only the pattern-specific triggers are here.

## Pattern object

```mermaid
stateDiagram-v2
    [*] --> Created: make_profile_pattern
    Created --> Placed: execute succeeds
    Created --> Failed: execute raises ValueError
    Placed --> Placed: recompute after a value, piece or frame change
    Placed --> Failed: execute raises ValueError
    Failed --> Placed: values fixed, recompute
    Placed --> [*]: deleted, copies deleted too
    Failed --> [*]: deleted
    Created --> [*]: Cancel on a new pattern
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | Created | first preview of the panel, or a script | panel: a piece and an edge are picked (`_wanted` not `None`); both: the references exist, or `ValueError` and nothing is made ([flows](flows.md#create-a-pattern-from-a-script)) | `ProfilePatternTaskPanel._preview` → `make_profile_pattern` |
| Created / Placed / Failed | Placed | recompute | piece and edge set; element found; Between faces: piece fits and can move (see [flows](flows.md#recompute-place-the-copies)) | `ProfilePattern.execute`, `_place_copies` |
| Created / Placed | Failed | recompute | any error of [the error list](flows.md#error-messages) | `ProfilePattern.execute` raises `ValueError`; the panel shows `_failures` |
| Placed / Failed | deleted | user deletes the pattern | — | `ProfilePattern.unsetupObject` removes every copy; the piece stays |
| Created | deleted | Cancel, or FreeCAD closes the panel | new pattern (`edited is None`) | `ProfilePatternTaskPanel._discard`: `abortTransaction`, else `removeObject` |

## Mode and Sense

```mermaid
stateDiagram-v2
    [*] --> CountAndPitch: default
    CountAndPitch --> BetweenFaces: Mode set
    BetweenFaces --> CountAndPitch: Mode set
    state CountAndPitch {
        [*] --> EdgeSense
        EdgeSense --> Inverted
        Inverted --> Symmetric
        Symmetric --> EdgeSense
        EdgeSense --> Symmetric
        Symmetric --> Inverted
        Inverted --> EdgeSense
    }
```

| Value | Copies | Piece moves? | Fields shown in the panel | Code |
|---|---|---|---|---|
| `Count and pitch` + `Edge sense` | `Count`, steps `+1..+Count` | no | Copies, Pitch, Sense | `count_and_pitch_steps` |
| `Count and pitch` + `Inverted` | `Count`, steps `−1..−Count` | no | same | `count_and_pitch_steps` |
| `Count and pitch` + `Symmetric` | `2 × Count`, both signs | no | same | `count_and_pitch_steps` |
| `Between faces` | `Count − 1` | yes, to the slot next to the first face, by `OffsetX` / `OffsetY` | Pieces (the original included), Face 1, Face 2, Gap / Pitch line | `ProfilePattern._between_faces`, `_show_fields` |

Any value can be set from the panel or the property editor. Guards on **Between faces**, from
`between_faces_problem`: the piece's profile is a profile with `OffsetX` and an attachment (`MapMode` not
`Deactivated`); the profile is not over several edges (`profile_chain.py:chain_problem`); over one arc, the edge is
parallel to the axis of the arc; the edge is across the profile's path (`abs(axis · direction) ≤ ACROSS_TOLERANCE`); no
expression drives an offset the move needs. A Folded Bar fails the first guard
([folded bars](../folded-bars/README.md)). The panel disables the Between faces item while the mode is Count and pitch
and a guard fails (`_show_fields`). The property editor has no such guard: the next recompute fails instead.

Changing `Count`, `Mode` or `Sense` outside a recompute, a restore or an Undo deletes the extra copies at once, in
the same Undo step (`ProfilePattern.onChanged` → `_drop_extra_copies`).

## Copy (Link)

```mermaid
stateDiagram-v2
    [*] --> Linked: _new_copy during execute
    Linked --> Linked: placement or PID updated
    Linked --> Relinked: newest piece changed
    Relinked --> Linked: execute places it
    Linked --> Removed: fewer copies needed
    Linked --> Removed: pattern deleted
    Removed --> [*]
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | Linked | recompute needs more copies | `len(copies) < len(moves)` | `ProfilePattern._new_copy` (`add_link`, `place_in_container_of`, then `LinkedObject`) |
| Linked | Linked | recompute | placement differs by more than `MOVE_TOLERANCE`; PID differs | `_place_copies`, then `purgeTouched` |
| Linked | Relinked | recompute of a marked document ([when](../recompute-and-observers/states.md#piecefollower-document-mark-per-follower-per-document)) | `LinkedObject != newest_piece(Piece)` | `follow_newest_pieces` (touches the pattern) |
| Linked | Removed | `Count` / `Mode` / `Sense` changed outside recompute | document not `Restoring`, `Transacting` or `Recomputing` | `_drop_extra_copies` |
| Linked | Removed | recompute needs fewer copies (any other cause) | — | `_place_copies`: out of its parent `Group`, then `removeObject` |
| Linked | Removed | pattern deleted | — | `unsetupObject` |

Visibility: hiding or showing the pattern does the same to its copies, except while the document is opened
(`_show_copies_as`). A pattern saved hidden with a copy shown opens shown (`show_if_copies_shown`,
`ViewProviderProfilePattern.finishRestoring`). A pattern saved without the GUI gets its view provider when it is
opened, after that check ([view restore](../recompute-and-observers/states.md#view-of-an-object-opened-in-the-gui)).

## Remembered element (edge or face)

Each link of `Edge` and `Faces` has an in-memory record in `_KEPT_ELEMENTS`.

```mermaid
stateDiagram-v2
    [*] --> Unknown
    Unknown --> Remembered: link set, document opened, Undo or Redo
    Remembered --> Remembered: found there, record updated (sure)
    Remembered --> Remembered: found elsewhere, record kept (not sure)
    Remembered --> Lost: nothing found
    Unknown --> Lost: name lost and nothing remembered
    Lost --> Remembered: link set again
```

| Case in `find_element` | Result | Sure | Code |
|---|---|---|---|
| Nothing remembered for this object, name valid | the link as it is | yes | `find_element` |
| The named element lies where the remembered one was (edge on its line, face on its plane) | the link as it is | yes | `_lies_on` |
| Another element of that kind lies there | that element (exact name first, else nearest the remembered point); the link is renamed | yes | `nearest`, `ProfilePattern._direction` / `_faces` |
| Edge: none on the line, some parallel | the nearest parallel edge, logged | no | `_parallel` |
| Face: none on the plane, the named face exists | the named face, logged | no | `find_element` |
| Nothing found, or name lost (`?Edge1`) with nothing remembered | `ValueError` naming the object | — | `_lost_error` |

When the edge found runs the other way, the direction is negated so the copies keep the sense of the edge picked
(`ProfilePattern._direction`). Links written during a recompute do not re-remember (`onChanged` skips `Recomputing`
and `Restoring`).

## Follow mark (pattern-specific triggers)

`NewestPieceObserver` adds to `PieceFollower`: `OWN_LINKS = ("Piece",)` (setting `Piece` by hand marks the document);
`concerns` is true when the document has a pattern; a pattern made or opened marks its document
(`ensure_observer().wait(doc)` in `__init__` and `onDocumentRestored`). During an Undo or Redo it records copies whose `LinkedObject`
changed, then re-remembers elements and shows their newest pieces (`slotUndoDocument`, `show_newest_pieces`,
`show_when_showable`: up to `SHOW_TRIES` 60 retries every `SHOW_RETRY_MS` 50 ms, GUI only).

## Panel

```mermaid
stateDiagram-v2
    [*] --> NoPreview: new pattern
    [*] --> Updated: edit, transaction opened
    NoPreview --> Updated: piece and edge picked
    Updated --> Pending: value typed or Update automatically off
    Pending --> Updated: timer or OK
    Updated --> Closed: OK commits or discards if unchanged
    Pending --> Closed: OK
    NoPreview --> Closed: Cancel
    Updated --> Closed: Cancel restores
    Pending --> Closed: Cancel restores
    Closed --> [*]
```

Status labels come from `_show_messages`: "No preview", "Pending changes" (`_previewed != _wanted()`), "Preview
updated". The transaction is "Create Profile Pattern" (opened at the first preview) or "Edit Profile Pattern" (opened
in `__init__` so Fx edits are inside it) (`_open_transaction`).

Armed Change button (`_armed`): `None`, `piece`, `edge` or `faces`. A Change button arms the next click for that
reference only; the pick releases it; `faces` needs two clicks (`_new_faces`). Switching to Count and pitch releases
`faces` (`_show_fields`). With nothing armed, a click only fills what is still missing (`_pick`).

## Findings

- **Piece left moved after Between faces.** Switching `Mode` from Between faces to Count and pitch never moves the
  piece back. In the panel, `_put_offsets_back(but=self._profile_of(self.piece))` skips the current piece's profile,
  so only Cancel restores it (`_discard`). From the property editor nothing restores it. The tutorial says of Count
  and pitch "The piece does not move", which is true but does not say it stays where Between faces put it.
- **Stale `Gap` and `Spacing`.** Only `_between_faces` writes them; in Count and pitch the read-only properties keep
  the last Between faces values. The panel hides them in that mode (`_show_fields`), the property editor does not.
- **Faces kept in Count and pitch.** `Faces` stays set and unused (comment in `_pick_piece`). Not a bug; it lets a
  switch back reuse them.
- **Copies removed during a recompute.** `_drop_extra_copies` skips `Recomputing`; a `Count` lowered by an expression
  during a recompute is handled by `_place_copies` instead.
  > Inferred: per the `_drop_extra_copies` docstring, copies deleted by a recompute "would get a Delete step of their
  > own, and its Undo would bring them back without the pattern". An expression-driven `Count` decrease may hit that
  > path. Needs confirmation (owner: sclMAX).
- **The factory checks less than the panel.** `make_profile_pattern` takes any object as the piece, without
  `is_piece`. A curved edge is only refused at the recompute ("the direction must be a straight edge"), as are faces that
  are not two planar ones, and only in Between faces.
  > Inferred: an edge or face given as an object of another document is not refused either; only the document of the
  > piece is checked. Not tried.
- **The factory docstring counts one copy too many.** It says Between faces makes "`count` copies"; `count` includes the
  original, so there are `count - 1` copies (`copies_needed`, `between_faces_moves`).
- **A piece picked in another document.** The panel looks up a click in the document it was made in
  (`ProfilePatternTaskPanel.addSelection`), and the pattern goes in the document of the piece, while the transaction and
  the recompute are of the panel's document (`_open_transaction`, `_preview`).
  > Inferred: such a pattern would be made outside the transaction and not recomputed. Not reproduced.
- **Newest piece depends on visibility.** With two ends built on the piece, `newest_piece` keeps the visible one;
  with none or several visible it falls back to the piece itself.
